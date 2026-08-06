import json

import constant
from slack_auth import *
import dynamodb


def process_slack_event(event):
    print(event)
    try:
        body = json.loads(event['body'])
        team_id = body['team_id']
        event_obj = body['event']
        event_type = event_obj['type']
        if 'user' in event_obj:
            user_id = event_obj['user']
        else:
            user_id = 'none'
    except Exception as e:
        print(e)
        return False

    # check if the request is a slack challenge request, i.e. 
    # just respond back with the challenge value in the req payload
    if 'challenge' in body:
        print('challenge request - returning challenge value')
        return {'challenge': body['challenge']}

    print(f'process_slack_event: team_id {team_id}, user_id {user_id}, event_type {event_type}')
    if event_type == 'app_home_opened':
        if 'X-Slack-Retry-Num' in event['headers']: # skip these
            print('skipping app_home_opened due to X-Slack-Retry-Num header being present.')
            return 'OK'
        # a user has opened the bot's app home page
        # check if it's an admin or a normal user and show the appropriate home view

        team_data = dynamodb.get_team_record(team_id)
        admins = list(map(lambda k: k['S'],team_data['admins']['L']))
        is_admin = user_id in admins
        view_data = constant.generate_app_home_base(is_admin, admins) # is_admin, defaults to False
        print(json.dumps(view_data))
        number_of_found_eggs = dynamodb.count_eggs_found_by_user(user_id)

        view_data['blocks'].append({
			'type': 'header',
			'text': {
				'type': 'plain_text',
				'text': 'Found Easter eggs',
			    'emoji': True
			}
		})
        view_data['blocks'].append({'type': 'divider'})

        if number_of_found_eggs <= 0:
            top_text = 'You haven\'t found any eggs yet!'
            alt_text = 'Keep looking!'
            image_url = constant.empty_yard_image
        else:
            plural_s = 's' if number_of_found_eggs > 1 else ''
            top_text = f'You have found {number_of_found_eggs} egg{plural_s}!'
            alt_text = 'Woohoo!'
            image_url = constant.found_eggs_image

        view_data['blocks'].append({
			'type': 'section',
			'text': {
				'type': 'mrkdwn',
				'text': top_text
			}
		})

        view_data['blocks'].append({
			'type': 'image',
			'image_url': image_url,
			'alt_text': alt_text
		})
        print('view_data:')
        print(json.dumps(view_data))
        try:
            slack_bot = slack.WebClient(dynamodb.get_team_token(team_id), timeout=30)
            slack_bot.views_publish(user_id=user_id, view=view_data)
            return True
        except Exception as e:
            print(e)
            return False

    elif event_type == 'app_uninstalled':
        print(f'app uninstalled from team_id {team_id} :(')

        # Fully purge the team (row + revoked token and its eggs) rather than leaving
        # orphaned data. This also drops it out of the sparse enabled-index. Any pending
        # EventBridge Scheduler entries self-delete when they fire (ad_hoc no-ops if the
        # team is gone).
        purged = dynamodb.purge_team(team_id)
        return True