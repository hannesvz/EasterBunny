import time
import random
import json
import uuid
import datetime

import constant

import boto3
import dynamodb
from slack_auth import *


# --- hide_easter_eggs - executed when someone hides an easter egg
def hide_easter_egg(team_id, egg_id):
    # check if egg is new - dedupe!
    egg_data = dynamodb.read_egg_record(team_id, egg_id)
    if not egg_data:
        return False

    print(f'egg_data: {egg_data}')

    if egg_data['Item']['status']['S'] != 'new':
        print(f'duplicate function call detected - skipping! egg_id {egg_id}')
        return False

    egg_fields = egg_id.split('#')
    channel = egg_fields[0]
    ts = egg_fields[1]

    print(f'hide_easter_egg dedupe test passed, executing normally')
    # immediately set the status from 'new' to 'hiding' - to prevent the dedupe check from triggering
    update_successful = dynamodb.set_egg_keys(team_id, egg_id, {'status': {'S':'hiding'}})

    # everything is ok, cycle through the emoji and then finally print the button
    time.sleep(random.randint(5,10))
    #time.sleep(random.randint(1,2)) # DEBUG

    slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)
    slack_bot.chat_update(channel=channel, ts=ts, text=f':{constant.emojis[1]}:')
    
    time.sleep(random.randint(5,10))
    #time.sleep(random.randint(1,2)) # DEBUG

    egg_button_blocks = constant.egg_button_blocks
    egg_button_blocks[0]['elements'][0]['value'] = f'{team_id}#{egg_id}'

    slack_bot.chat_update(channel=channel, ts=ts, blocks=egg_button_blocks)
    
    # update the egg status to 'hidden'
    update_successful = dynamodb.set_egg_keys(team_id, egg_id, {'status': {'S':'hidden'}})
    return True


def discover_easter_egg(value, user_id, trigger_id):
    try:
        split_value = value.split('#')
        team_id = split_value[0]
        channel = split_value[1]
        ts = split_value[2]
        thread_ts = split_value[3]
        egg_id = f'{channel}#{ts}#{thread_ts}'
    except Exception as e:
        print(f'failed to parse value passed in discover_easter_egg: {value}')
        return False

    # first get the state of this egg - it might have been caught already!
    egg_data = dynamodb.read_egg_record(team_id, egg_id)
    if egg_data['Item']['status']['S'] == 'discovered':
        # egg has been snatched by someone else!
        snatcher = egg_data['Item']['found_by']
        slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)
        slack_bot.views_open(trigger_id=trigger_id, view=constant.discover_egg_too_late_modal_base(snatcher))
    else:
        print(f'updating egg_id {egg_id} with status = discovered')
        update_successful = dynamodb.set_egg_keys(team_id, egg_id, {'found_by': {'S':user_id}, 'status': {'S':'discovered'}})
        print(f'showing egg discovered modal to user {user_id} for {egg_id}')
        slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)
        slack_bot.views_open(trigger_id=trigger_id, view=constant.discover_egg_modal_base())
        print(f'deleting slack msg for {egg_id}')
        slack_bot.chat_delete(channel=channel, ts=ts)
    
    return True


def ad_hoc_hide_easter_egg(team_id, input_channel=None, team_data=None):
    if not team_data:
        team_data = dynamodb.get_team_record(team_id)
    # make sure the team being requested exists and is enabled
    if not team_data:
        return False,'team_non_existent'

    try:
        status = team_data['status']['S']
        # token = team_data['token']['S']
        decrypted_token = dynamodb.get_team_token(team_id)
        slack_bot = slack.WebClient(decrypted_token, timeout=30)
    except Exception as e:
        return False,'team_record_invalid_format'

    if not status == 'enabled':
        return False,'team_not_enabled'

    channels = team_data['channels']['L']
    random.shuffle(channels)
    thread_ts = None # maybe hide the eggs in threads later?

    # elect a random channel if one was not passed
    channel_elected = False
    if input_channel:
        channel = input_channel
    else:
        for random_channel in channels:
            print(f'random_channel: {random_channel}')
            eggs_already_present = dynamodb.find_undiscovered_eggs_in_channel(team_id, random_channel['S'])
            if len(eggs_already_present) > 0:
                pass
            else:
                channel_elected = True
                channel = random_channel['S']
                break
        if not channel_elected:
            return False,'all_channels_already_have_eggs'

    # check if there is already an egg in this channel
    eggs_already_present = dynamodb.find_undiscovered_eggs_in_channel(team_id, channel)
    if len(eggs_already_present) > 0:
        print(f'an egg is already present in {channel} but someone tried hiding another one!')
        return f'too_many_eggs#{trigger_id}' # return the trigger to pop up a modal

    # post the message to slack with the starter emoji
    slack_res = slack_bot.chat_postMessage(channel=channel, thread_ts=thread_ts, text=f':{constant.emojis[0]}:')
    if not slack_res['ok']:
        print('posting message to slack failed!')
        return False,'initial_emoji_message_failed'

    ts = slack_res.data.get('ts')
    egg_id = f'{channel}#{ts}#{thread_ts}'
    write_successful = dynamodb.write_new_egg_record(team_id, egg_id, 'new')
    if not write_successful:
        print('something went wrong writing to ddb - deleting the slack message!')
        slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)
        slack_bot.chat_deleteMessage(channel=channel, ts=ts)
        return False
    # fire off the function which will start the whole process -
    # since this will be a single execution of the main function, do the whole thing right here (not in a separate lambda call)
    hide_successful = hide_easter_egg(team_id, egg_id)
    print(f'result of ad_hoc_hide_easter_egg for team_id {team_id}: {hide_successful}')
    return hide_successful


def schedule_eggs(cron_type):
    print(f'cron_type {cron_type} called. scheduling some eggs...')
    # pull all enabled teams (Query on the sparse enabled-index, not a Scan)
    res = dynamodb.get_enabled_teams()
    try:
        # filter the ddb list response and reformat it into a better format
        filter_name = f'eggs_per_{cron_type}'
        teams_with_scheduled_eggs = list(filter(lambda k: int(k[filter_name]['N']) > 0, res))
        reformatted_team_list = list(map(lambda k: {'team_id': k['team_id']['S'], 'total': int(k[filter_name]['N'])}, teams_with_scheduled_eggs))
    except Exception as e:
        print(e)
        return False

    # calculate the possible date range for the current cron_type
    now = int(time.time())
    if cron_type == 'hour':
        end_time = now + (60 * 60)
    elif cron_type == 'day':
        end_time = now + (60 * 60 * 24)
    elif cron_type == 'week':
        end_time = now + (60 * 60 * 24 * 7)

    # For each egg, create a one-off, self-deleting EventBridge Scheduler entry at a random
    # time in the window. Each schedule fires once, invokes this Lambda with {ad_hoc, team_id},
    # then deletes itself (ActionAfterCompletion=DELETE) — no polling loop, no schedules table.
    scheduler = boto3.client('scheduler', region_name=os.environ['AWS_REGION'])
    group      = os.environ['scheduler_group']
    role_arn   = os.environ['scheduler_role_arn']
    target_arn = os.environ['function_arn']

    created = 0
    for team in reformatted_team_list:
        team_id = team['team_id']
        total = team['total']
        for i in range(0, total):
            # a random moment in the window; guard against landing in the past by creation time
            schedule_time = max(random.randrange(now, end_time), int(time.time()) + 5)
            at = datetime.datetime.utcfromtimestamp(schedule_time).strftime('%Y-%m-%dT%H:%M:%S')
            name = f'egg-{team_id}-{uuid.uuid4().hex}'
            try:
                scheduler.create_schedule(
                    Name=name,
                    GroupName=group,
                    ScheduleExpression=f'at({at})',
                    ScheduleExpressionTimezone='UTC',
                    FlexibleTimeWindow={'Mode': 'OFF'},
                    ActionAfterCompletion='DELETE',
                    Target={
                        'Arn': target_arn,
                        'RoleArn': role_arn,
                        'Input': json.dumps({'ad_hoc': True, 'team_id': team_id}),
                    },
                )
                created += 1
            except Exception as e:
                print(f'failed to create schedule {name} at {at}: {e}')

    print(f'schedule_eggs ({cron_type}) created {created} one-off schedules')
    return True