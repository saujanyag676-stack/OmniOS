# Website testing

Use **Website Testing** to compare the same page on three real platforms. The page runner is shared by the Windows desktop and GitHub Actions. Results are saved locally. The platform labels describe where each browser ran.

| Target | Browser | Where it runs |
| --- | --- | --- |
| Windows | Microsoft Edge | The Windows computer running OmniOS |
| Ubuntu | Google Chrome | GitHub's standard Ubuntu 24.04 runner |
| macOS | Playwright WebKit | GitHub's standard macOS runner |

WebKit on macOS is a useful compatibility check. It uses Playwright's browser build rather than the Safari app. The narrow viewport changes the dimensions of a desktop browser. [Playwright browser documentation](https://playwright.dev/python/docs/browsers)

## First local check

1. Open **Website Testing** and enter a website you own or have permission to test. For example, use your development server at `http://localhost:3000/`.
2. Keep **Windows** selected. Pick a viewport and optionally enter a heading or button label that should appear on the page.
3. Select **Run website check**. Edge opens in a fresh headless browser context without your regular browser session. No GitHub account is needed for this mode.

## Free Ubuntu and macOS checks

GitHub Actions offers free standard hosted runners for public repositories. The workflow uses those runners. Its reports, inputs and logs can be public. Use a public test page with no personal information, credentials or sensitive text. [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [Hosted runner platforms](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)

1. Install [GitHub CLI](https://cli.github.com/) on the Windows host and run `gh auth login` for GitHub.com. The desktop uses this existing login. OmniOS does not request or store a personal access token in the UI.
2. Use a public fork of [OmniOS](https://github.com/saujanyag676-stack/OmniOS) with Actions enabled and write access. The repository owner can use the original repository. Check that `.github/workflows/website.yml` exists on its default branch. The workflow is triggered on demand and uses read-only repository permissions. [Workflow dispatch permissions](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)
3. Enter a public HTTPS page without credentials, query parameters, fragments or custom ports. Select **Ubuntu** and **macOS** along with **Windows**, or pick a subset. Enter the public repository as `owner/repository`. You can set `OMNIOS_GITHUB_REPO` before startup to change the default.
4. Confirm that the test inputs and remote evidence may be public, then select **Run website check**. The desktop first runs Edge if selected, then dispatches the remote checks. No VM setup or cloud account is needed.

If GitHub rejects the run, check `gh auth status`, Actions access and the repository name. When remote jobs are queued, the comparison shows their status and the link to the workflow. If you close OmniOS after dispatch, reopening the app resumes synchronization of pending remote jobs. Artifacts are retained on GitHub for two days. Reopen the app within that window to collect them.

## Read and export a comparison

A check passes when the page loads with a successful HTTP response, the body is visible, any expected text appears, no uncaught page exceptions occur, the page fits horizontally and the screenshot succeeds. Console warnings, failed resource requests and console errors are recorded separately. A failed setup or missing report never counts as a pass.

Use the comparison to inspect the browser versions, HTTP responses, durations, screenshots and error messages. The duration includes browser launch and capture. Click any screenshot to enlarge it. **Export report** becomes available after all selected targets finish, GitHub confirms the workflow has ended when applicable, and the service saves all reported screenshots. A completed run can include genuine failures. The ZIP contains `report.json` and the captured PNGs. The dashboard also links to recent runs. The service stores results and screenshots in `websites.sqlite3` in the OmniOS library.

This version checks one page at a time. For authenticated browser sessions, scripted multi-page flows or interactive access to the remote desktop, additional tooling is needed.
