import os
import json
import datetime

from slack_auth import *
import slack_events
import slack_interactivity
import dynamodb
import easter_eggs
import boto3


def response_body(code, body, headers=None):
    response_body_data = {
        'statusCode': code,
        'headers': headers,
        'body': body
    }
    return response_body_data


def lambda_handler(event, context):
    if 'testing' in event:
        team_id = event['team_id']
        decrypted_token = dynamodb.get_team_token(team_id)
        print(decrypted_token)
        return response_body(200,'', '')

    if 'ad_hoc' in event:
        # an ad hoc execution has been requested, hiding an egg (usually from a timer event)
        if 'team_id' in event:
            team_id = event['team_id']
        else:
            # no team_id, abort
            print(f'ad hoc execution requested but no team_id was passed - aborting')
            return response_body(200,'', '')
        if 'channel' in event:
            channel = event['channel']
        else:
            channel = None
        result = easter_eggs.ad_hoc_hide_easter_egg(team_id, channel)
        return response_body(200, result)

    if 'cron' in event:
        cron_type = event['cron']
        result = easter_eggs.schedule_eggs(cron_type)
        return response_body(200, '')

    if 'path' in event:
        # otherwise run things normally for everything else
        path = event['path']
    else:
        return response_body(404, '')

    # NOTE: the homepage and /installed pages are now served as static content from
    # S3 + CloudFront (see static/), not from this Lambda.

    if path == '/slackauth':
        try:
            query_strings = event['queryStringParameters']
            code = query_strings['code']
            state = query_strings['state']
            res = register_team(code, state)
            if res:
                return response_body(301, '', {'location': os.environ['installed_redirect_url']})
            else:
                raise ValueError('register_team_failed')
        except Exception as e:
            print(e)
            return response_body(401, '')

    # --- hide_easter_egg - manually executed from within lambda ---
    if path == '/hide_easter_egg':
        print('lambda function fired with path = /hide_easter_egg...')
        # check the poor man's signing secret
        if not 'slack_signing_secret' in event or slack_signing_secret != event['slack_signing_secret']:
            return response_body(401, '')

        try:
            team_id = event['team_id']
            channel = event['channel']
            ts = event['ts']
            if 'thread_ts' in event:
                thread_ts = event['thread_ts']
            else:
                thread_ts = 'None'
            egg_id = f'{channel}#{ts}#{thread_ts}'
        except Exception as e:
            print(e)
            return response_body(400, '')

        print(f'starting easter_eggs.hide_easter_egg with {team_id} {egg_id}')
        hide_successful = easter_eggs.hide_easter_egg(team_id, egg_id)
        return response_body(200, '')

    if path in ['/slackevents', '/slackinteractivity']:
        # check if the request is a slackevents challenge request (they are not verified)
        challenge_record = is_challenge_record(event)
        if challenge_record:
            return response_body(200, json.dumps(challenge_record))

        # check if the request is verified
        request_verified = verify_slack_request(event)
        if not request_verified:
            return response_body(401, 'Unauthorized')

    # --- slackevents - app home opened and button clicks ---
    if path == '/slackevents':
        res = slack_events.process_slack_event(event)
        if res:
            return response_body(200, json.dumps(res))
        else:
            return response_body(400, '')

    # --- slackinteractivity - form submissions
    elif path == '/slackinteractivity':
        res = slack_interactivity.process_slack_interactivity(event)
        if res == 'OK':
            print(f'slack_interactivity.process_slack_interactivity exited with result: {res}')
            return response_body(200, '') # this MUST be an empty string or else the modal fails to close!!!
        elif isinstance(res, str) and res.startswith('{'):
            # a Slack response_action payload (e.g. validation errors) — return it as JSON
            return response_body(200, res, {'Content-type': 'application/json'})
        elif isinstance(res, str) and res.startswith('too_many_eggs'):
            return response_body(200, '') # this is temporary. just close the modal. figure this out later - TODO
        else:
            return response_body(400, '')

    else:
        # any other paths than the ones above are unhandled and are denied
        return response_body(400, '')