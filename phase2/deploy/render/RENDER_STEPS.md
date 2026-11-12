# Put the app on Render (free plan), click by click

No Terminal needed. Everything happens in the browser. It takes about 15 minutes, most of it
waiting for the first build.

**How it works:** Render reads `render.yaml` (repository root) and builds
`phase2/deploy/render/Dockerfile` straight from GitHub. The models are not in git, so during the
build Render downloads them from DagsHub (the shared DVC storage). For that it needs one DagsHub
token, which you paste into Render as a *Secret File*. The token never goes into git or the image.

Before you start, the latest code (with `render.yaml`) must be on GitHub `main`.

## 1. Copy a DagsHub token

1. Go to https://dagshub.com and sign in as **Dia-Arora**.
2. Click your profile picture (top right) → **Your settings** → **Tokens** (left menu).
3. Either copy the existing **Default Access Token** (click the copy icon), or click
   **Generate new token**, give it a name such as `render`, and copy it.
4. Keep it on your clipboard. Do not paste it anywhere except Render (step 4).

## 2. Create a Render account

1. Go to https://render.com and click **Get Started**.
2. Click **GitHub** to sign up with your GitHub account, and approve the GitHub screen.
   No credit card is asked for the free plan.

## 3. Create the service from the Blueprint

1. In the Render dashboard, click **New +** (top right) → **Blueprint**.
2. Under *Connect a repository*, if `AI-Assisted-ReadMe-Scorer` is not listed: click
   **Configure account** (or *Connect GitHub*), choose **Only select repositories**, pick
   **Dia-Arora/AI-Assisted-ReadMe-Scorer**, and click **Install** / **Save**.
3. Back in Render, click **Connect** next to `Dia-Arora/AI-Assisted-ReadMe-Scorer`.
4. Give the Blueprint a name, e.g. `readme-quality-analyzer`. Branch: **main**.
   Render shows one web service, `readme-quality-analyzer` (plan *Free*).
5. Click **Deploy Blueprint** (or **Apply**).

The first build **will fail** at the "DVC pull failed" step. That is expected: the token is not
there yet. Continue with step 4.

## 4. Add the DagsHub token as a Secret File

1. In the dashboard, click the service **readme-quality-analyzer**.
2. In the left menu click **Environment**.
3. Scroll to **Secret Files** → **+ Add Secret File**.
4. **Filename:** `dagshub_token` (exactly this, all lowercase, no extension).
5. **Contents:** paste the DagsHub token from step 1. Nothing else, no spaces.
6. Click **Save, rebuild, and deploy** (or **Save changes**, then top right
   **Manual Deploy → Deploy latest commit**).

## 5. Wait for the build and open the app

1. Click **Events** or **Logs** in the left menu. The build takes about 5–10 minutes. You
   should see `classifier.joblib: MD5 OK` in the build log and finally **Your service is live**.
2. The address is at the top of the service page, e.g.
   `https://readme-quality-analyzer.onrender.com` (Render may add a few letters if the name is taken).
3. Open these:
   - `<address>/ui/` the app itself; paste a README and click analyse.
   - `<address>/health` should show `"models_loaded":true` and `"source":"registry"`.
   - `<address>/docs` the API documentation.

## Good to know

- **Sleeping:** on the free plan the app sleeps after 15 minutes without visitors. The next
  visit takes about a minute to wake it up. Open it a minute before a demo.
- **Updates:** every push to `main` rebuilds and redeploys automatically.
- **New model version:** after registering a new version, run
  `python phase2/deploy/build_bundle.py`, then `dvc add phase2/deploy/bundle/mlflow_registry`,
  `dvc push`, and commit `phase2/deploy/bundle/mlflow_registry.dvc`. Render picks it up on the next deploy.
- **Token expired or wrong:** the build fails with "DVC pull failed". Make a new DagsHub token
  and replace the contents of the `dagshub_token` Secret File (step 4).
- **Memory:** measured 370 MB peak at start-up and ~180 MB afterwards in a 512 MB container
  (Render free limit is 512 MB).
- The app is still a `candidate` model (`production_approved=false`); every result shows the
  disclaimer.
