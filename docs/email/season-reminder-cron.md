# Season reminder cron

This cron is not in `render.yaml`. Do not add it until someone means to send mail.

`RIO_SEASON_REMINDER` unset means `scripts/season_reminder.py` sends nothing and the reminder routes are missing. `1`, `true`, `yes`, or `on` allows the job to send. Any other value stays off. The job does not wait for a weekday. Each run sends to confirmed rows that have not been sent, then deletes those rows.

`RIO_SEASON_REMINDER_KEY` is the Resend sending key. Leave it empty until a send should go out. The script does not call Resend while the key is empty. A request stores nothing while that key is empty, and the confirm message is not sent.

Nothing is sent before the confirm click. The confirm message is the only mail until that click. The season reminder is one message after it. A second run does not send it again, because the row is gone. Unsubscribe is one click and deletes the row before that send.

The row stores a name, an email, and a token hash. It has no account id. The template `docs/email/season-reminder.html` is filled by this job. It is not a Supabase Auth template. `supabase/migrations/044_season_reminders.sql` is that table. Run that file before turning the flag on. 044 replaces the spec's 025.

The schedule below is a daily check at 15:00 UTC. The block is commented so it cannot be applied as written.

```yaml
# disabled: do not paste into render.yaml until RIO_SEASON_REMINDER is meant to send.
# RIO_SEASON_REMINDER unset means the job sends nothing even if this cron exists.
# - type: cron
#   name: rio-season-reminder
#   runtime: python
#   plan: starter
#   schedule: "0 15 * * *"
#   buildCommand: pip install -r requirements.txt
#   startCommand: python scripts/season_reminder.py
#   envVars:
#     - key: PYTHON_VERSION
#       value: "3.12.11"
#     - key: RIO_SUPABASE_URL
#       sync: false
#     - key: RIO_SUPABASE_SERVICE_ROLE_KEY
#       sync: false
#     - key: RIO_FRONTEND_ORIGIN
#       sync: false
#     - key: RIO_SEASON_REMINDER
#       sync: false
#     - key: RIO_SEASON_REMINDER_KEY
#       sync: false
```
