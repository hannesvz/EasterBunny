import time
import json
import os
import boto3

from cryptography.fernet import Fernet
from botocore.exceptions import ClientError

from config import get_secret

token_enc_key = get_secret('token_enc_key')


def read_egg_record(team_id, egg_id):
    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        res = ddb.get_item(
            TableName='easterbunny_eggs',
            Key={
                'team_id': { # partition_key
                    'S': team_id
                },
                'egg_id': { # sort_key
                    'S': egg_id
                }
            })
        return res
    except Exception as e:
        print(e)
        return False


def write_new_egg_record(team_id, egg_id, status):
    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        res = ddb.put_item(
            TableName='easterbunny_eggs',
            Item={
                'team_id': {
                    'S': team_id
                },
                'egg_id': {
                    'S': egg_id
                },
                'status': {
                    'S': status
                }
            })
        return True
    except Exception as e:
        print(e)
        return False


def discover_egg_if_available(team_id, egg_id, user_id):
    # Atomically claim an egg for user_id. The ConditionExpression makes the "is it still
    # available?" check and the "mark it discovered" write a single DynamoDB operation, so
    # if two users click the button within milliseconds exactly one UpdateItem satisfies the
    # condition and wins — there is no read-then-write race, no last-writer-wins overwrite,
    # and no double "you found it!".
    #   returns (True, user_id)    -> this caller won the egg
    #           (False, winner_id) -> someone else already had it; winner_id is their user id
    #           (False, None)      -> the egg row is missing or an unexpected error occurred
    try:
        ddb = boto3.client('dynamodb', region_name=os.environ['AWS_REGION'])
        ddb.update_item(
            TableName='easterbunny_eggs',
            Key={
                'team_id': {
                    'S': team_id
                },
                'egg_id': {
                    'S': egg_id
                }
            },
            ExpressionAttributeNames={
                '#status': 'status',
                '#found_by': 'found_by'
            },
            ExpressionAttributeValues={
                ':discovered': {'S': 'discovered'},
                ':found_by': {'S': user_id}
            },
            UpdateExpression='SET #status = :discovered, #found_by = :found_by',
            # only win if the egg exists and has not already been discovered
            ConditionExpression='attribute_exists(egg_id) AND #status <> :discovered',
            # on a lost race, hand us back the row as it stands so we can read the winner
            ReturnValuesOnConditionCheckFailure='ALL_OLD'
        )
        return True, user_id
    except ClientError as e:
        if e.response['Error']['Code'] == 'ConditionalCheckFailedException':
            # someone else got here first (or the egg row is gone) - dig the winner out of
            # the old item that ReturnValuesOnConditionCheckFailure handed back
            item = e.response.get('Item') or {}
            winner_id = item.get('found_by', {}).get('S')
            return False, winner_id
        print(e)
        return False, None
    except Exception as e:
        print(e)
        return False, None


def set_egg_keys(team_id, egg_id, changes):
    expression_attribute_names = {}
    expression_attribute_values = {}
    update_expression_list = []
    for key_name,key_value in changes.items():
        expression_attribute_names[f'#{key_name}'] = key_name
        expression_attribute_values[f':{key_name}'] = key_value
        update_expression_list.append(f'#{key_name} = :{key_name}')
    update_expression = 'SET ' + ', '.join(update_expression_list)

    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        res = ddb.update_item(
            TableName='easterbunny_eggs',
            Key={
                'team_id': {
                    'S': team_id
                },
                'egg_id': {
                    'S': egg_id
                }
            },
            ExpressionAttributeNames=expression_attribute_names,
            ExpressionAttributeValues=expression_attribute_values,
            UpdateExpression=update_expression
            )
        return True
    except Exception as e:
        print(e)
        return False


def set_team_keys(team_id, changes):
    expression_attribute_names = {}
    expression_attribute_values = {}
    update_expression_list = []
    for key_name,key_value in changes.items():
        expression_attribute_names[f'#{key_name}'] = key_name
        expression_attribute_values[f':{key_name}'] = key_value
        update_expression_list.append(f'#{key_name} = :{key_name}')
    update_expression = 'SET ' + ', '.join(update_expression_list)

    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        res = ddb.update_item(
            TableName='easterbunny_teams',
            Key={
                'team_id': {
                    'S': team_id
                }
            },
            ExpressionAttributeNames=expression_attribute_names,
            ExpressionAttributeValues=expression_attribute_values,
            UpdateExpression=update_expression
            )
        return True
    except Exception as e:
        print(e)
        return False


def get_team_record(team_id):
    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        res = ddb.get_item(
            TableName='easterbunny_teams',
            Key={
                'team_id': { # partition_key
                    'S': team_id
                }
            })
        item = res['Item']
        return item
    except Exception as e:
        print(e)
        print(f'get_team_record failed! team_id: {team_id}')
        return False


def get_batch_team_records(team_ids):
    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        res = ddb.batch_get_item(
            RequestItems={
                'easterbunny_teams': {
                    'Keys': list(map(lambda k: {'team_id': {'S': k}}, team_ids))
                }
            }
        )
        items = res['Responses']['easterbunny_teams']
        res_items = {}
        # reform the data into a dict with keys named after the team_id
        for item in items:
            res_items[item['team_id']['S']] = item
        return res_items
    except Exception as e:
        print(e)
        print(f'get_batch_team_records failed! team_ids: {team_ids}')
        return False


def get_team_token(team_id):
    try:
        res = get_team_record(team_id)
        encrypted_token = res['token']['S']

        # decode the key
        f = Fernet(token_enc_key)
        decrypted_token_binary = f.decrypt(encrypted_token.encode())
        decrypted_token = decrypted_token_binary.decode()
        return decrypted_token
    except Exception as e:
        print(e)
        print(f'get_team_token failed! team_id: {team_id}')
        return False


def write_new_team_record(team_id, token, bot_user_id, team_name, authed_user, initial_channels):
    if authed_user:
        authed_users = [{'S': authed_user}]
    else:
        authed_users = []
    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        res = ddb.put_item(
            TableName='easterbunny_teams',
            Item={
                'team_id': {
                    'S': team_id
                },
                'token': {
                    'S': token
                },
                'bot_user_id': {
                    'S': bot_user_id
                },
                'team_name': {
                    'S': team_name
                },
                'status': {
                    'S': 'enabled'
                },
                'enabled_flag': {  # sparse GSI key — present only while enabled
                    'S': '1'
                },
                'admins': {
                    'L': authed_users
                },
                'channels': {
                    'L': initial_channels
                },
                'eggs_per_day': {
                    'N': '0'
                },
                'eggs_per_hour': {
                    'N': '0'
                },
                'eggs_per_week': {
                    'N': '0'
                }
            })
        return True
    except Exception as e:
        print(e)
        return False


def count_eggs_found_by_user(found_by):
    # Only the count is ever needed (leaderboard number), so query the KEYS_ONLY GSI with
    # Select=COUNT — no items are materialised. Paginated for correctness at scale.
    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        total = 0
        kwargs = dict(
            TableName='easterbunny_eggs',
            IndexName='found_by-index',
            Select='COUNT',
            ExpressionAttributeNames={'#found_by': 'found_by'},
            ExpressionAttributeValues={':v_found_by': {'S': found_by}},
            KeyConditionExpression='#found_by = :v_found_by',
        )
        while True:
            res = ddb.query(**kwargs)
            total += res.get('Count', 0)
            last_key = res.get('LastEvaluatedKey')
            if not last_key:
                break
            kwargs['ExclusiveStartKey'] = last_key
        return total
    except Exception as e:
        print(e)
        print(f'count_eggs_found_by_user failed! found_by: {found_by}')
        return 0


def find_undiscovered_eggs_in_channel(team_id, channel):
    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        res = ddb.query(
            TableName='easterbunny_eggs',
            ExpressionAttributeNames={
                '#team_id': 'team_id',
                '#egg_id': 'egg_id',
                '#status': 'status'
            },
            ExpressionAttributeValues={
                ':v_team_id': { 'S': team_id },
                ':v_channel': { 'S': channel },
                ':discovered': { 'S': 'discovered' }
            },
            KeyConditionExpression='#team_id = :v_team_id AND begins_with (#egg_id, :v_channel)',
            FilterExpression='#status <> :discovered'
        )
        return res['Items']
    except Exception as e:
        print(e)
        print(f'find_undiscovered_eggs_in_channel failed! team_id: {team_id}; channel: {channel}')
        return False


def get_enabled_teams():
    # Query the sparse enabled-index (only enabled teams carry enabled_flag) instead of
    # scanning the whole teams table. The GSI projects eggs_per_hour/day/week, so no
    # base-table fetch is needed. Paginated for correctness at scale.
    try:
        ddb = boto3.client('dynamodb',region_name=os.environ['AWS_REGION'])
        items = []
        kwargs = dict(
            TableName='easterbunny_teams',
            IndexName='enabled-index',
            ExpressionAttributeNames={'#enabled_flag': 'enabled_flag'},
            ExpressionAttributeValues={':v_enabled': {'S': '1'}},
            KeyConditionExpression='#enabled_flag = :v_enabled',
        )
        while True:
            res = ddb.query(**kwargs)
            items.extend(res['Items'])
            last_key = res.get('LastEvaluatedKey')
            if not last_key:
                break
            kwargs['ExclusiveStartKey'] = last_key
        return items
    except Exception as e:
        print(e)
        print(f'get_enabled_teams failed!')
        return False


def _batch_delete(table_name, keys):
    # Delete a list of key dicts, chunked to DynamoDB's 25-item BatchWriteItem limit,
    # retrying any UnprocessedItems.
    ddb = boto3.client('dynamodb', region_name=os.environ['AWS_REGION'])
    for i in range(0, len(keys), 25):
        chunk = keys[i:i + 25]
        request_items = {table_name: [{'DeleteRequest': {'Key': k}} for k in chunk]}
        res = ddb.batch_write_item(RequestItems=request_items)
        unprocessed = res.get('UnprocessedItems') or {}
        attempts = 0
        while unprocessed and attempts < 5:
            res = ddb.batch_write_item(RequestItems=unprocessed)
            unprocessed = res.get('UnprocessedItems') or {}
            attempts += 1


def _delete_all_by_team(table_name, team_id, key_names):
    # Query every item for a team (base-table PK = team_id) and batch-delete them.
    ddb = boto3.client('dynamodb', region_name=os.environ['AWS_REGION'])
    keys = []
    kwargs = dict(
        TableName=table_name,
        ExpressionAttributeNames={'#team_id': 'team_id'},
        ExpressionAttributeValues={':v_team_id': {'S': team_id}},
        KeyConditionExpression='#team_id = :v_team_id',
        ProjectionExpression=', '.join('#' + n for n in key_names),
    )
    kwargs['ExpressionAttributeNames'].update({'#' + n: n for n in key_names})
    while True:
        res = ddb.query(**kwargs)
        keys.extend({n: it[n] for n in key_names} for it in res['Items'])
        last_key = res.get('LastEvaluatedKey')
        if not last_key:
            break
        kwargs['ExclusiveStartKey'] = last_key
    _batch_delete(table_name, keys)


def purge_team(team_id):
    # Full cleanup when a team uninstalls: remove the team row (and its revoked token) and
    # all of its eggs, rather than leaving orphaned data around. Any pending EventBridge
    # Scheduler entries for the team are left to self-delete when they fire; the ad_hoc
    # handler no-ops for a team that is no longer enabled.
    try:
        _delete_all_by_team('easterbunny_eggs', team_id, ['team_id', 'egg_id'])
        ddb = boto3.client('dynamodb', region_name=os.environ['AWS_REGION'])
        ddb.delete_item(
            TableName='easterbunny_teams',
            Key={'team_id': {'S': team_id}},
        )
        return True
    except Exception as e:
        print(e)
        print(f'purge_team failed! team_id: {team_id}')
        return False