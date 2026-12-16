# M1 gate: one lesson, a phone and a laptop, one progress state

The gate (README roadmap, `add-study-server` proposal): **one lesson studied partly on a phone and partly on
a laptop, both using the installed app, shows one progress state.** Task 6.1 stays open until that has been
done on real devices; this page says what is already proven by tests and gives the steps for the rest.

## What the tests already prove

Everything below runs in CI, so none of it can go stale unnoticed.

| Claim | Test |
|---|---|
| Answers on one device show on another, and the lesson resumes at the same card | `test_answers_on_the_phone_show_on_the_laptop_and_the_lesson_resumes_there` |
| A reset is seen by every device, and the history stays | `test_resetting_a_chapter_keeps_the_history_and_every_device_sees_the_reset` |
| The home screen's counts come from the server | `test_the_lesson_home_shows_progress_from_the_server` |
| Answers given with no server are kept and sent later, also across a reload | `test_answers_are_kept_and_sent_when_the_server_comes_back`, `test_unsent_answers_survive_a_reload` |
| The browser finds the app installable, and the check notices a page with no manifest | `test_the_browser_finds_the_app_installable`, `test_the_installability_check_does_notice_a_page_with_no_manifest` |
| The installed app starts with the server stopped and says so | `test_the_installed_app_starts_from_the_cache_and_says_when_the_server_cannot_be_reached` |
| A deployed version runs at the next launch, never in the middle of a lesson | `test_a_version_deployed_while_the_app_is_closed_runs_at_the_next_launch`, `test_a_deploy_never_swaps_code_in_the_middle_of_a_lesson` |
| An expired access-proxy session shows "Sign in again" and loses no answers | `test_an_expired_proxy_session_shows_a_notice_with_a_link_that_reaches_the_proxys_sign_in`, `test_answers_given_after_the_session_expired_are_kept_and_sent_after_signing_in` |
| A full lesson run asks only the app's own origin | `test_a_full_lesson_run_makes_requests_to_the_servers_origin_only` |
| Data survives removing and recreating the container | `tools/check_container.py` (CI job `container`) |

## What only real devices can show

A browser test cannot tell whether a phone installs the app from its own menu, whether its home-screen icon
looks right, or whether your tunnel and access proxy behave the way the stand-in proxy does. These steps do.

Before you start, have cardinal running somewhere both devices reach over HTTPS (a tunnel with an access proxy,
or token mode behind HTTPS; see [`docs/deploy.md`](../../../docs/deploy.md)) with one lesson imported
(`cardinal import --bundled`, or your own).

- [ ] **Install on the laptop.** Open the address in Chrome or Edge and install the app from the address bar.
  It opens in its own window and shows the lesson home.
- [ ] **Install on the phone.** Android: menu, *Install app*. iPhone: Share, *Add to Home Screen*. If it is token
  mode, open `/pair#<token>` first. The icon on the home screen is the cardinal, not a blank tile or a letter.
- [ ] **Study on the laptop.** Open one lesson and answer at least five questions across two chapters, then leave
  it partway through a chapter by closing the window.
- [ ] **Continue on the phone.** Open the installed app. The home screen shows the same "done" counts for that
  lesson and its resume row names the card you left. Open it: you land on that card, and the questions you
  answered show as answered.
- [ ] **Study on the phone.** Answer three more questions in the chapter you were in.
- [ ] **Back on the laptop.** Open the installed app again. The counts include the phone's three answers and
  the lesson resumes at the phone's card.
- [ ] **No network on the phone.** Turn on airplane mode and open the installed app. It opens and says it cannot
  reach the server, rather than showing a blank page. Turn the network back on and use *Try again*.
- [ ] **A new version.** After you deploy a changed cardinal, the app on each device keeps working until you next
  launch it, and then runs the new version. Mid-lesson, the menu offers *Update ready* and nothing changes under you.
- [ ] **Session expiry (access-proxy deployments only).** When the proxy's session ends, the installed app shows
  *Sign in again* in its menu, the link reaches the proxy's sign-in, and answers you gave meanwhile are there
  afterwards.

Record the result here when it is done, and tick task 6.1 in `tasks.md`:

- Date:
- Devices (kind and browser only):
- Deployment (loopback, token or proxy):
- Result and anything that behaved differently from the list:
