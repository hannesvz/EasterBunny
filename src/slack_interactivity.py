import json
from urllib.parse import parse_qs

import constant
from slack_auth import *
import dynamodb
import easter_eggs

import boto3


def get_slack_form_fields(view_state):
    form_fields = {}
    fields = list(view_state['values'].values())
    for field in fields:
        for field_tuple in list(field.items()):
            field_name = field_tuple[0]
            field_data = field_tuple[1]
            if field_data['type'] == 'static_select':
                form_fields[field_name] = field_data['selected_option']['value']
            elif field_data['type'] == 'plain_text_input':
                form_fields[field_name] = field_data['value']
            elif field_data['type'] == 'external_select':
                form_fields[field_name] = field_data['selected_option']['value']
            elif field_data['type'] == 'channels_select':
                form_fields[field_name] = field_data['selected_channel']
            elif field_data['type'] == 'checkboxes':
                form_fields[field_name] = field_data['selected_options']
            elif field_data['type'] == 'datepicker':
                form_fields[field_name] = field_data['selected_date']
            elif field_data['type'] == 'radio_buttons':
                form_fields[field_name] = field_data['selected_option']['value']
            elif field_data['type'] == 'multi_users_select':
                form_fields[field_name] = field_data['selected_users']
            elif field_data['type'] == 'multi_channels_select':
                form_fields[field_name] = field_data['selected_channels']
    return form_fields


def process_slack_interactivity(event):
    payload_json = None
    try:
        body = parse_qs(event['body'])
        payload_raw = body['payload'][0]
        payload_json = json.loads(payload_raw) # thanks slack... 🖕

        action_type = payload_json['type']
        user = payload_json['user']
        user_id = user['id']
        username = user['name']
        team_id = user['team_id']
    except Exception as e:
        print(e)
        return False

    print(f'process_slack_interactivity: team_id {team_id}, user_id {user_id}, username {username}, action_type {action_type}')

    if action_type == 'block_actions':
        print('block_actions called')
        value = ''
        try:
            action_id = payload_json['actions'][0]['action_id']
            trigger_id = payload_json['trigger_id']
            # some block_actions like changing a dropdown don't have a value - ignore them
            if 'value' in payload_json['actions'][0]:
                value = payload_json['actions'][0]['value']
        except Exception as e:
            print(e)
            return False

        if action_id == 'button_hide_egg':
            print('action_id: button_hide_egg')
            view_data = constant.hide_egg_modal_base
            slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)
            slack_bot.views_open(trigger_id=trigger_id, view=view_data)

        elif action_id == 'button_manage_admins':
            print('action_id: button_manage_admins')
            team_data = dynamodb.get_team_record(team_id)
            view_data = constant.manage_admins_modal_base(team_data)
            slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)
            slack_bot.views_open(trigger_id=trigger_id, view=view_data)

        elif action_id == 'button_manage_channels':
            print('action_id: button_manage_channels')
            team_data = dynamodb.get_team_record(team_id)
            view_data = constant.manage_channels_modal_base(team_data)
            slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)
            slack_bot.views_open(trigger_id=trigger_id, view=view_data)

        elif action_id == 'channel_to_hide_egg':
            pass # do nothing, the user simply selected a channel
            # print('action_id: channel_to_hide_egg')
            # print(json.dumps(payload_json))
            # selected_channel = payload_json['actions'][0]['selected_channel']
            # print(f'ready to hide an egg in channel {selected_channel}!')

        elif action_id == 'button_discover_easter_egg':
            easter_eggs.discover_easter_egg(value, user_id, trigger_id)

    elif action_type == 'view_submission':
        print('view_submission called')
        print(json.dumps(payload_json))
        view_state = payload_json['view']['state']
        form_fields = get_slack_form_fields(view_state)
        trigger_id = payload_json['trigger_id']

        if 'channel_to_hide_egg' in form_fields:
            channel = form_fields['channel_to_hide_egg']
            thread_ts = None # maybe hide the eggs in threads later?
            try:
                # get the token for this team now - it is used by both of the following actions
                slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)

                # check if there is already an egg in this channel
                eggs_already_present = dynamodb.find_undiscovered_eggs_in_channel(team_id, channel)
                if len(eggs_already_present) > 0:
                    print(f'an egg is already present in {channel} but someone tried hiding another one!')
                    return f'too_many_eggs#{trigger_id}' # return the trigger to pop up a modal

                # post the message to slack with the starter emoji
                slack_res = slack_bot.chat_postMessage(channel=channel, thread_ts=thread_ts, text=f':{constant.emojis[0]}:')
                if not slack_res['ok']:
                    print('posting message to slack failed!')
                    return False

                ts = slack_res.data.get('ts')
                egg_id = f'{channel}#{ts}#{thread_ts}'
                write_successful = dynamodb.write_new_egg_record(team_id, egg_id, 'new')
                if not write_successful:
                    print('something went wrong writing to ddb - deleting the slack message!')
                    slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)
                    slack_bot.chat_deleteMessage(channel=channel, ts=ts)
                    return False
                # fire off the function which will start the whole process -
                # this function involves many delays, so a separate function call is needed
                l = boto3.client('lambda',region_name=os.environ['AWS_REGION'])
                lambda_payload_data = {
                    'path': '/hide_easter_egg',
                    'egg_id': egg_id,
                    'ts': ts,
                    'team_id': team_id,
                    'channel': channel,
                    'thread_ts': thread_ts,
                    'slack_signing_secret': slack_signing_secret
                }
                lambda_payload_data_bytes = json.dumps(lambda_payload_data).encode()
                lambda_res = l.invoke(
                    FunctionName='easterbunny',
                    InvocationType='Event',
                    LogType='None',
                    Payload=lambda_payload_data_bytes
                )
                print(f'result of executing lambda function: {lambda_res}')
            except Exception as e:
                print(f'error encountered while processing view_submission!\n{e}')
                return 'OK'

        elif 'multi_users_select_action' in form_fields:
            # a new submission has been made editing the list of admins in the multi_users_select modal
            # marshal the data and update the ddb table for the requested team
            multi_users_select_action = form_fields['multi_users_select_action']
            if len(multi_users_select_action) > constant.MAX_ADMINS:
                return json.dumps({
                    'response_action': 'errors',
                    'errors': {'admins_block': f'Please select at most {constant.MAX_ADMINS} users.'}
                })
            changes = {
                'admins': {
                    'L': list(map(lambda k: {'S': k}, multi_users_select_action))
                }
            }
            dynamodb.set_team_keys(team_id, changes)
            return 'OK'

        elif 'multi_channels_select_action' in form_fields:
            # a new submission has been made editing the list of channels in the multi_channels_select modal
            # marshal the data and update the ddb table for the requested team
            multi_channels_select_action = form_fields['multi_channels_select_action']
            if len(multi_channels_select_action) > constant.MAX_CHANNELS:
                return json.dumps({
                    'response_action': 'errors',
                    'errors': {'channels_block': f'Please select at most {constant.MAX_CHANNELS} channels.'}
                })
            eggs_per_hour = form_fields['radio_buttons_eggs_per_hour']
            eggs_per_day = form_fields['radio_buttons_eggs_per_day']
            eggs_per_week = form_fields['radio_buttons_eggs_per_week']
            changes = {
                'channels': {
                    'L': list(map(lambda k: {'S': k}, multi_channels_select_action))
                },
                'eggs_per_hour': {
                    'N': eggs_per_hour
                },
                'eggs_per_day': {
                    'N': eggs_per_day
                },
                'eggs_per_week': {
                    'N': eggs_per_week
                }
            }
            dynamodb.set_team_keys(team_id, changes)
            return 'OK'

    return 'OK'