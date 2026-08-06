# DynamoDB tables. Names are hardcoded in the app source and must not change.
# All tables use on-demand (PAY_PER_REQUEST) billing: cheapest at low/spiky volume and
# no throttling. GSIs are designed so every hot-path access is a Query, never a Scan.

resource "aws_dynamodb_table" "teams" {
  name         = "easterbunny_teams"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "team_id"

  attribute {
    name = "team_id"
    type = "S"
  }
  # Sparse flag: present ("1") only on enabled teams, so the scheduling cron can Query
  # just the enabled teams instead of Scanning the whole table.
  attribute {
    name = "enabled_flag"
    type = "S"
  }

  global_secondary_index {
    name               = "enabled-index"
    hash_key           = "enabled_flag"
    projection_type    = "INCLUDE"
    non_key_attributes = ["eggs_per_hour", "eggs_per_day", "eggs_per_week"]
  }
}

resource "aws_dynamodb_table" "eggs" {
  name         = "easterbunny_eggs"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "team_id"
  range_key    = "egg_id"

  attribute {
    name = "team_id"
    type = "S"
  }
  attribute {
    name = "egg_id"
    type = "S"
  }
  attribute {
    name = "found_by"
    type = "S"
  }

  # Sparse (only discovered eggs have found_by). KEYS_ONLY — the app only counts these,
  # it never reads the projected attributes.
  global_secondary_index {
    name            = "found_by-index"
    hash_key        = "found_by"
    projection_type = "KEYS_ONLY"
  }
}
