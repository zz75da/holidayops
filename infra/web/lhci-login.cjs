// Lighthouse CI signs in before auditing (the pages need a session). The user and password
// are the run's synthetic account, created by infra/web/serve_stack.py and passed by env only.
module.exports = async (browser) => {
  const page = await browser.newPage();
  await page.goto(`${process.env.WEB_BASE}/login/`);
  await page.type("#id_username", process.env.WEB_USER);
  await page.type("#id_password", process.env.WEB_PASSWORD);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
  if (page.url().includes("/login/")) {
    throw new Error("Lighthouse login failed");
  }
  await page.close();
};
