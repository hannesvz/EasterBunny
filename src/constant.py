import os
import random

emojis = os.environ['emojis'].split(',')

# Base URL of the static asset host (S3 + CloudFront). Images are served from <base>/img/.
STATIC_BASE = os.environ.get('static_base_url', 'https://easterbunny.co.za')

# Caps on user-controlled lists (bounds DynamoDB item growth, Slack view size, and the
# per-channel query cost of the egg-hiding loop). Enforced in the UI (max_selected_items)
# and re-checked server-side on submission.
MAX_CHANNELS = int(os.environ.get('max_channels', '50'))
MAX_ADMINS = int(os.environ.get('max_admins', '30'))

empty_yard_image = f'{STATIC_BASE}/img/empty-yard.jpg'
found_eggs_image = f'{STATIC_BASE}/img/found-eggs.jpg'

def generate_app_home_base(is_admin=False, admins=[]):
	data = {
		'type': 'home',
		'blocks': []
	}

	if is_admin:
		# add the Admin settings header
		data['blocks'].append({
				'type': 'header',
				'text': {
					'type': 'plain_text',
					'text': f'Admin settings',
					'emoji': True
				}
			})
		# add in the hide egg button
		data['blocks'].append({
				'type': 'actions',
				'elements': [
					{
						'type': 'button',
						'text': {
							'type': 'plain_text',
							'text': 'Hide egg :egg:',
							'emoji': True
						},
						'value': 'button_hide_egg_value',
						'action_id': 'button_hide_egg'
					},
					{
						'type': 'button',
						'text': {
							'type': 'plain_text',
							'text': 'Manage admins :gear:',
							'emoji': True
						},
						'value': 'button_manage_admins_value',
						'action_id': 'button_manage_admins'
					},
					{
						'type': 'button',
						'text': {
							'type': 'plain_text',
							'text': 'Manage auto-eggs :rabbit2:',
							'emoji': True
						},
						'value': 'button_manage_channels_value',
						'action_id': 'button_manage_channels'
					}
				]
			})

		data['blocks'].append({
				'type': 'divider'
			})
	return data


hide_egg_modal_base = {
	'type': 'modal',
	'title': {
		'type': 'plain_text',
		'text': 'Select a channel',
		'emoji': True
	},
	'submit': {
		'type': 'plain_text',
		'text': 'Hide egg!',
		'emoji': True
	},
	'close': {
		'type': 'plain_text',
		'text': 'Cancel',
		'emoji': True
	},
	'blocks': [
		{
			'type': 'actions',
			'elements': [
				{
					'type': 'channels_select',
					'placeholder': {
						'type': 'plain_text',
						'text': 'Select a channel',
						'emoji': True
					},
					'action_id': 'channel_to_hide_egg'
				}
			]
		}
	]
}

too_many_eggs_modal_base = {
	'type': 'modal',
	'title': {
		'type': 'plain_text',
		'text': 'Wait a minute',
		'emoji': True
	},
	'close': {
		'type': 'plain_text',
		'text': 'Close',
		'emoji': True
	},
	'blocks': [
		{
			'type': 'section',
			'text': {
				'type': 'mrkdwn',
				'text': ':x: There is already an egg hidden in this channel!'
			}
		}
	]
}

discover_egg_images = [
	f'{STATIC_BASE}/img/discover-1.jpg',
	f'{STATIC_BASE}/img/discover-2.jpg',
	f'{STATIC_BASE}/img/discover-3.jpg',
	f'{STATIC_BASE}/img/discover-4.jpg',
	f'{STATIC_BASE}/img/discover-5.jpg'
]

def discover_egg_modal_base():
	discover_egg_modal_base_data = {
		'type': 'modal',
		'title': {
			'type': 'plain_text',
			'text': 'You found an Easter Egg!',
			'emoji': True
		},
		'blocks': [
			{
				'type': 'image',
				'image_url': random.choice(discover_egg_images),
				'alt_text': 'Yay!'
			}
		]
	}
	return discover_egg_modal_base_data


def discover_egg_too_late_modal_base(snatcher):
	# The winner mention must live in a mrkdwn section block, not the title: modal titles are
	# plain_text (max 24 chars) and would render "<@U123>" literally instead of as a mention.
	if snatcher:
		message_text = f'You were too slow! <@{snatcher}> just snatched it. 🥚'
	else:
		message_text = 'You were too slow! Someone just snatched it. 🥚'
	discover_egg_modal_base_data = {
		'type': 'modal',
		'title': {
			'type': 'plain_text',
			'text': 'Too slow!',
			'emoji': True
		},
		'blocks': [
			{
				'type': 'section',
				'text': {
					'type': 'mrkdwn',
					'text': message_text
				}
			},
			{
				'type': 'image',
				'image_url': empty_yard_image,
				'alt_text': 'Too slow!'
			}
		]
	}
	return discover_egg_modal_base_data


egg_button_blocks = [
    {
        'type': 'actions',
        'elements': [
            {
                'text': {
                    'emoji': True,
                    'text': f':egg:',
                    'type': 'plain_text'
                },
                'action_id': 'button_discover_easter_egg',
           'type': 'button',
           'value': 'egg_id'
            }
        ]
    }
]

def manage_admins_modal_base(team_data):
	admins = list(map(lambda k: k['S'],team_data['admins']['L']))
	modal_data = {
		'type': 'modal',
		'title': {
			'type': 'plain_text',
			'text': 'Manage admins',
			'emoji': True
		},
		'submit': {
			'type': 'plain_text',
			'text': 'Save',
			'emoji': True
		},
		'close': {
			'type': 'plain_text',
			'text': 'Cancel',
			'emoji': True
		},
		'blocks': [
			{
				'type': 'input',
				'block_id': 'admins_block',
				'element': {
					'type': 'multi_users_select',
					'placeholder': {
						'type': 'plain_text',
						'text': 'Select users',
						'emoji': True
					},
					'action_id': 'multi_users_select_action',
					'initial_users': admins,
					'max_selected_items': MAX_ADMINS
				},
				'label': {
					'type': 'plain_text',
					'text': 'Select the users that can manage Easter egg settings',
					'emoji': True
				}
			}
		]
	}
	return modal_data


def manage_channels_modal_base(team_data):
	channels = list(map(lambda k: k['S'],team_data['channels']['L']))
	# these will be strings, as is the fashion with ddb marshalled data. keep it like that, because slack wants strings too.
	eggs_per_hour = team_data['eggs_per_hour']['N']
	eggs_per_day = team_data['eggs_per_day']['N']
	eggs_per_week = team_data['eggs_per_week']['N']

	modal_data = {
		'type': 'modal',
		'title': {
			'type': 'plain_text',
			'text': 'Manage auto',
			'emoji': True
		},
		'submit': {
			'type': 'plain_text',
			'text': 'Save',
			'emoji': True
		},
		'close': {
			'type': 'plain_text',
			'text': 'Cancel',
			'emoji': True
		},
		'blocks': [
			{
				'type': 'input',
				'block_id': 'channels_block',
				'element': {
					'type': 'multi_channels_select',
					'placeholder': {
						'type': 'plain_text',
						'text': 'Select channels',
						'emoji': True
					},
					'action_id': 'multi_channels_select_action',
					'initial_channels': channels,
					'max_selected_items': MAX_CHANNELS
				},
				'label': {
					'type': 'plain_text',
					'text': 'Select the channels where eggs will be automatically hidden',
					'emoji': True
				}
			},
			{
				'type': 'input',
				'label': {
					'type': 'plain_text',
					'text': 'Number of eggs per hour',
					'emoji': True
				},
				'element': {
					'type': 'radio_buttons',
					'initial_option': {
						'text': {
							'type': 'plain_text',
							'text': eggs_per_hour,
							'emoji': True
						},
						'value': eggs_per_hour
					},
					'options': [
						{
							'text': {
								'type': 'plain_text',
								'text': '0',
								'emoji': True
							},
							'value': '0'
						},
						{
							'text': {
								'type': 'plain_text',
								'text': '1',
								'emoji': True
							},
							'value': '1'
						},
						{
							'text': {
								'type': 'plain_text',
								'text': '2',
								'emoji': True
							},
							'value': '2'
						}
					],
					'action_id': 'radio_buttons_eggs_per_hour'
				}
			},
			{
				'type': 'input',
				'label': {
					'type': 'plain_text',
					'text': 'Number of eggs per day',
					'emoji': True
				},
				'element': {
					'type': 'radio_buttons',
					'initial_option': {
						'text': {
							'type': 'plain_text',
							'text': eggs_per_day,
							'emoji': True
						},
						'value': eggs_per_day
					},
					'options': [
						{
							'text': {
								'type': 'plain_text',
								'text': '0',
								'emoji': True
							},
							'value': '0'
						},
						{
							'text': {
								'type': 'plain_text',
								'text': '1',
								'emoji': True
							},
							'value': '1'
						},
						{
							'text': {
								'type': 'plain_text',
								'text': '2',
								'emoji': True
							},
							'value': '2'
						}
					],
					'action_id': 'radio_buttons_eggs_per_day'
				}
			},
			{
				'type': 'input',
				'label': {
					'type': 'plain_text',
					'text': 'Number of eggs per week',
					'emoji': True
				},
				'element': {
					'type': 'radio_buttons',
					'initial_option': {
						'text': {
							'type': 'plain_text',
							'text': eggs_per_week,
							'emoji': True
						},
						'value': eggs_per_week
					},
					'options': [
						{
							'text': {
								'type': 'plain_text',
								'text': '0',
								'emoji': True
							},
							'value': '0'
						},
						{
							'text': {
								'type': 'plain_text',
								'text': '1',
								'emoji': True
							},
							'value': '1'
						},
						{
							'text': {
								'type': 'plain_text',
								'text': '2',
								'emoji': True
							},
							'value': '2'
						}
					],
					'action_id': 'radio_buttons_eggs_per_week'
				}
			}
		]
	}
	print(modal_data)
	return modal_data