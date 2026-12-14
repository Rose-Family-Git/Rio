# Weekly digest cron

This cron is not in `render.yaml`. Do not add it until someone means to send mail.

`RIO_WEEKLY_DIGEST` unset means `scripts/weekly_digest.py` sends nothing. `1`, `true`, or `on` allows a send on the configured weekday. The default weekday is Sunday, UTC. Set `RIO_WEEKLY_DIGEST_DAY` to another weekday name (`Monday` through `Saturday`) to move it. An unknown value stays Sunday.

`RIO_WEEKLY_DIGEST_KEY` is the Resend sending key. Leave it empty until a send should go out. The script does not call Resend while the key is empty. `RIO_WEEKLY_EMAIL_SECRET` signs the opt-out link. Leave that empty and the message tells the athlete to turn weekly email off in Settings.

Only `profiles.weekly_email` true receives a message. The body is that account's own week review, coach picks, and race days. The template `docs/email/weekly.html` is filled by this job. It is not a Supabase Auth template.

`supabase/migrations/042_weekly_digest_sends.sql` stores the account and the week key after a send. Run that file before turning the flag on. A second run in the same week sends nothing.

The schedule below is a daily check at 14:00 UTC. The script still sends only on the configured weekday. The block is commented so it cannot be applied as written.

```yaml
# disabled: do not paste into render.yaml until RIO_WEEKLY_DIGEST is meant to send.
# RIO_WEEKLY_DIGEST unset means the job sends nothing even if this cron exists.
# - type: cron
#   name: rio-weekly-digest
#   runtime: python
#   plan: starter
#   schedule: "0 14 * * *"
#   buildCommand: pip install -r requirements.txt
#   startCommand: python scripts/weekly_digest.py
#   envVars:
#     - key: PYTHON_VERSION
#       value: "3.12.11"
#     - key: RIO_SUPABASE_URL
#       sync: false
#     - key: RIO_SUPABASE_SERVICE_ROLE_KEY
#       sync: false
#     - key: RIO_FRONTEND_ORIGIN
#       sync: false
#     - key: RIO_WEEKLY_EMAIL_SECRET
#       sync: false
#     - key: RIO_WEEKLY_DIGEST
#       sync: false
#     - key: RIO_WEEKLY_DIGEST_DAY
#       sync: false
#     - key: RIO_WEEKLY_DIGEST_KEY
#       sync: false
```
