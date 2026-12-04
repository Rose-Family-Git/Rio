# RIO web

The Next.js app. The live site is `https://www.riorunning.com`. Streamlit stays up at `https://riotraining.streamlit.app` and links here. `rio-one-mocha.vercel.app` and `rio-rio-44fa.vercel.app` serve this same build and show a note with that link. They are not redirected.

## Run it with the API

From the repository root:

```bash
bash scripts/dev-local.sh
```

The API listens on `http://127.0.0.1:8000`. This app listens on `http://127.0.0.1:3000`. The script uses the local account file and does not read production Supabase settings. See `docs/migration/step3-plan.md`.

`NEXT_PUBLIC_RIO_API_URL` is the API origin. It defaults to `http://localhost:8000`. The cookie is the API's `rio_hosted` cookie. Requests send it with `credentials: "include"`.

`NEXT_PUBLIC_GOOGLE_AUTH_ENABLED=true` shows Continue with Google. Anything else hides it. The button is RIO's own control first; Google's script loads only after a tap. `NEXT_PUBLIC_GOOGLE_CLIENT_ID` is the public Web client id. On `www.riorunning.com` and `riorunning.com`, both together load Google's own button after that tap, so the account chooser names RIO. Anywhere else, or without the client id, the older redirect starts on the same tap. The Google client secret is not an env var in this app. The setup is `docs/google-auth-setup.md`.

`NEXT_PUBLIC_PASSWORD_RESET_ENABLED` is the string `true` only after Supabase is sending mail through Resend. Until then, Log in hides **Forgot password?** and `/forgot-password` returns to Log in. It is not a secret. The dashboard steps are `docs/resend-email-setup.md`. The e2e server sets it so the hosted log-in still shows the link.

`NEXT_PUBLIC_GA_ID` is the public GA4 measurement id. It is not a secret. Unset, or any value that is not `G-` plus letters and digits, hides the banner and loads no analytics script. When it is set, a banner asks first. Accept loads the Google tag from googletagmanager.com. Decline stores `rio-analytics=declined` in localStorage and loads nothing. The e2e server sets a fake id so that banner can be tested. The privacy page states the same rule.

The test site sets that variable to `/api` and sets `RIO_API_ORIGIN` to the Render origin. Next rewrites `/api/*` onto that origin, so the browser stays on the Vercel host. A laptop leaves `RIO_API_ORIGIN` unset and this rewrite stays off. The checklist is `docs/migration/deploy-test.md`.

Fonts and photos are not committed under `web/public`. `ui/static/fonts` and `ui/static/photos` are the source of truth, and Streamlit serves those files. `npm run dev` and `npm run build` copy them into `web/public/fonts` and `web/public/photos` as ordinary files before Next starts. Those two folders are gitignored. The URLs stay `/fonts/*` and `/photos/*`.

```bash
npm run lint
npm run typecheck
npm test
npm run build
```
