// Lighthouse CI signs in before auditing (the pages need a session). The user and password
// are the run's synthetic account, created by infra/web/serve_stack.py and passed by env only.
//
// LHCI calls this script before every URL, and the session survives (disableStorageReset):
// from the second URL on the browser is already signed in. The login page then also shows the
// header's "Log out" form, whose submit button comes first: clicking the first submit button
// logged the user out (deep gates, 23 Dec). So: skip when signed in, and submit the login
// form itself (Enter in its password field).
module.exports = async (browser) => {
  const page = await browser.newPage();
  try {
    await page.goto(`${process.env.WEB_BASE}/requests/`);
    if (!new URL(page.url()).pathname.startsWith("/login/")) {
      return; // already signed in
    }
    await page.type("#id_username", process.env.WEB_USER);
    await page.type("#id_password", process.env.WEB_PASSWORD);
    await Promise.all([page.waitForNavigation(), page.keyboard.press("Enter")]);
    if (new URL(page.url()).pathname.startsWith("/login/")) {
      // The page's own alert text only: never the password.
      const alert = await page.$eval('[role="alert"]', (el) => el.textContent.trim()).catch(
        () => "no alert on the page",
      );
      throw new Error(`Lighthouse login failed: ${alert}`);
    }
  } finally {
    await page.close();
  }
};
