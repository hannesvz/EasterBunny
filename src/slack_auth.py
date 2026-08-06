import os
import time
import hmac
import hashlib
import json

from cryptography.fernet import Fernet

import slack_sdk as slack  # slack_sdk is the modern successor to the deprecated slackclient
import dynamodb
from config import get_secret

# Secrets come from SSM at runtime; non-secret config stays in env vars.
slack_bot_token = get_secret('slack_bot_token')
slack_signing_secret = get_secret('slack_signing_secret')
client_secret = get_secret('client_secret')
slack_app_state = get_secret('slack_app_state')
token_enc_key = get_secret('token_enc_key')

client_id = os.environ['client_id']

# function to verify requests from slack with the signing secret
# from here https://the-digital-owl.co.uk/2020/05/22/verifying-slack-requests-in-python/
def verify_slack_request(event):
    # Convert your signing secret to bytes
    slack_signing_secret_bytes = bytes(slack_signing_secret, "utf-8")
    event_body = event['body']
    validated = False
    try:
        # Check if the required headers are present in the event
        slack_request_timestamp = event['headers']['X-Slack-Request-Timestamp']
        slack_signature = event['headers']['X-Slack-Signature']
        # Check that the request is no more than 60 seconds old
        if (int(time.time()) - int(slack_request_timestamp)) > 60:
            print('Verification failed. Request is out of date.')
            validated = False
        # Create a basestring by concatenating the version, the request timestamp, and the request body
        basestring = f"v0:{slack_request_timestamp}:{event_body}".encode("utf-8")
        # Hash the basestring using your signing secret, take the hex digest, and prefix with the version number
        my_signature = ('v0=' + hmac.new(slack_signing_secret_bytes, basestring, hashlib.sha256).hexdigest())
        # Compare the resulting signature with the signature on the request to verify the request
        if hmac.compare_digest(my_signature, slack_signature):
            validated = True
        else:
            print('Verification failed. Signature invalid.')
            validated = False
    except Exception as e:
        print(e)
        validated = False
    return validated


def register_team(code, state):
    try:
        client = slack.WebClient()
        slack_res = client.oauth_v2_access(code=code, client_id=client_id, client_secret=client_secret)
        team = slack_res.get('team')
        team_id = team['id']
        team_name = team['name']
        token = slack_res.get('access_token')
        bot_user_id = slack_res.get('bot_user_id')
        try:
            authed_user = slack_res['authed_user']['id']
        except Exception as e:
            print(f'failed to read authed_user from slack_res.')
            print(json.dumps(slack_res))
            authed_user = None
        # get team's random channel's channel id
        try:
            slack_bot = slack.WebClient(token, timeout=30)
            slack_res = slack_bot.conversations_list()
            initial_channels_raw = list(filter(lambda k: k['name'] in ['random','general'], slack_res.data['channels']))
            initial_channels = list(map(lambda k: {'S': k['id']}, initial_channels_raw))
        except Exception as e:
            print(f'failed to read initial channels')
            print(json.dumps(slack_res))
            initial_channels = []
    except Exception as e:
        print(f'error encountered during register_team: {e}')
        return False

    # encrypt key for storage in ddb
    f = Fernet(token_enc_key)
    encrypted_token_binary = f.encrypt(token.encode())
    encrypted_token = encrypted_token_binary.decode()

    res = dynamodb.write_new_team_record(team_id, encrypted_token, bot_user_id, team_name, authed_user, initial_channels)
    print(f'results of writing data to ddb for team_id {team_id}: {res}')
    return True


def is_challenge_record(event):
    try:
        body = json.loads(event['body'])
    except Exception as e:
        return False
    if 'challenge' in body:
        print('challenge request - returning challenge value')
        return {'challenge': body['challenge']}
    else:
        return None