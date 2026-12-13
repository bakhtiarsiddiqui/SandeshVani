import { audit } from "./accessibility.mjs";
import { expect, test } from '@playwright/test';

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/**', route => route.fulfill({ status: 401, json: {} }));
});

test('login screen uses the SandeshVani theme and accessible form labels', async ({ page }) => {
  await page.goto('/login');

  await expect(page).toHaveTitle('SandeshVani');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'sandeshvani');
  await expect(page.getByRole('heading', { name: 'Sign In', exact: true })).toBeVisible();
  await expect(page.getByLabel(/Institutional Email/)).toBeVisible();
  await expect(page.getByLabel(/^Password/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Sign In' })).toBeVisible();
});

test('login validation, registration and password recovery navigation work without an API', async ({ page }) => {
  await page.goto('/login');

  await page.getByRole('button', { name: 'Sign In' }).click();
  await expect(page.getByRole('alert')).toContainText('Please enter both email and password.');

  await page.getByRole('button', { name: 'Create an account' }).click();
  await expect(page.getByRole('heading', { name: 'Create Account' })).toBeVisible();
  await expect(page.getByLabel(/^Full Name/)).toBeVisible();
  await expect(page.getByLabel(/Institutional Email/)).toBeVisible();

  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Forgot password?' }).click();
  await expect(page.getByRole('heading', { name: 'Recover Password' })).toBeVisible();
  await expect(page.getByLabel(/Institutional Email/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Send Recovery Link' })).toBeVisible();
});

test('verification and reset-token URLs render the correct forms', async ({ page }) => {
  await page.goto('/?verify_token=browser-smoke-token');
  await expect(page.getByRole('heading', { name: 'Verify Email Address' })).toBeVisible();
  await expect(page.getByLabel(/Verification Token/)).toBeVisible();

  await page.goto('/?reset_token=browser-smoke-token');
  await expect(page.getByRole('heading', { name: 'Set New Password' })).toBeVisible();
  await expect(page.getByLabel(/Recovery Token/)).toHaveValue('browser-smoke-token');
  await expect(page.getByLabel(/^New Password/)).toBeVisible();
});

test('keyboard navigation exposes the visible focus indicator', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === 'mobile-chromium', 'Keyboard-only focus is checked in desktop Chromium.');
  await page.goto('/login');
  const email = page.getByLabel(/Institutional Email/);
  await expect(email).toBeVisible();
  await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');

  await expect(page.getByRole('radio', { name: 'Organization account' })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(email).toBeFocused();
  await expect.poll(() => email.evaluate((element) => getComputedStyle(element).outlineWidth)).toBe('3px');
});

test('authenticated dashboard remains usable with sandbox-only sample data', async ({ page }) => {
  await page.route('**/api/v1/auth/refresh', (route) => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ access_token: 'browser-test-access-token', csrf_token: 'browser-test-csrf-token' }),
  }));
  await page.route('**/api/v1/auth/me', (route) => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      user: { id: 'browser-user', email: 'operator@example.com', full_name: 'Browser Operator' },
      active_organization: null,
      organizations: [],
      roles: [],
      permissions: [],
    }),
  }));
  await page.route('**/api/v1/platform/me', (route) => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ platform_roles: [], platform_permissions: [] }),
  }));

  await page.goto('/');
  // Wait for auth bootstrap (refresh → me → platform/me) then click Overview in the sidebar.
  await page.waitForLoadState('networkidle');
  // The app renders the authenticated shell. Navigate to the Overview workspace.
  await page.getByRole('button', { name: 'Overview', exact: true }).first().click();
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole('region', { name: 'Sandbox Environment Banner' })).toContainText('No real SMS');
  await expect(page.getByText('Sample data')).toBeVisible();
  await expect(page.getByText('Dengue prevention advisory').first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Recent campaigns' })).toBeVisible();

  await expect(page.getByRole('button', { name: 'Approve', exact: true }).first()).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Reject', exact: true }).first()).toBeDisabled();

  const dimensions = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth);
});

for (const theme of ['dark', 'light']) {
  test('public journeys and platform fixture in ' + theme, async ({ page }, info) => {
    test.setTimeout(120000);
    test.skip(info.project.name !== 'desktop-chromium');
    const capture = async name => {
      for (const [width, height] of [[1280,800],[1920,1080],[1440,900]]) {
        await page.setViewportSize({ width, height });
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      }
      await audit(page, '../docs/v2/' + theme + '/audit-' + name);
      await page.screenshot({path: '../docs/v2/' + theme + '/view-' + name + '.png', fullPage:true});
    };
    await page.goto('/');
    await page.getByRole('heading', {name:/One message/}).waitFor();
    if (theme === 'light') await page.getByRole('button', { name:'Use light theme' }).click();
    await page.reload();
    await page.getByRole('button', {name:theme === 'light' ? 'Use dark theme' : 'Use light theme'}).waitFor();
    await page.locator('#solutions img').scrollIntoViewIfNeeded();
    await page.evaluate(() => Promise.all([...document.images].map(i=>i.decode())));
    await expect(page.locator('[lang=ur]')).toHaveCSS('direction','rtl');
    await capture('landing');
    for (const section of ['platform', 'solutions', 'workflow', 'about']) {
      await page.locator('nav a[href="#' + section + '"]').click();
      await expect(page).toHaveURL(new RegExp('#' + section + '$'));
      await expect(page.locator('#' + section)).toBeInViewport();
    }
    await page.getByRole('link', {name:'Support'}).click();
    await page.locator('#support summary').click();
    await page.getByRole('link', {name:'request a recovery link'}).click();
    await page.getByRole('heading', {name:'Recover Password'}).waitFor();
    await page.goBack();
    await page.getByRole('heading', {name:/One message/}).waitFor();
    await page.getByRole('link',{name:/Get started/}).first().click();
    await page.getByRole('heading',{name:'Create Account'}).waitFor();
    await capture('register');
    await page.goto('/login');
    await page.getByLabel(/Institutional Email/).waitFor();
    await capture('login');
    await page.getByRole('button',{name:'Forgot password?'}).click();
    await capture('recover');
    await page.reload();
    await page.getByRole('heading', {name:'Recover Password'}).waitFor();
    await page.goBack();
    await page.getByRole('heading', {name:'Sign In', exact:true}).waitFor();
    await page.goForward();
    await page.getByRole('heading', {name:'Recover Password'}).waitFor();
    for (const action of ['verify','reset']) {
      await page.goto('/?' + action + '_token=fixture');
      await page.getByLabel(/Token/).first().waitFor();
      await capture(action);
      expect(page.url()).not.toContain('fixture');
      await page.reload();
      await expect(page.getByLabel(/Token/).first()).toHaveValue('');
    }
    const fixture = (path, json) => page.route('**/api/v1/' + path, r => r.fulfill({ json }));
    await fixture('auth/refresh', {access_token:'fixture', csrf_token:'fixture'});
    await fixture('auth/me', {user:{id:'fixture',email:'operator@example.com'},active_organization:null,organizations:[],roles:[],permissions:[]});
    await fixture('platform/me',{platform_roles:['platform_operator'],platform_permissions:[]});
    await page.goto('/');
    await page.locator('.rail').getByRole('button',{name:'Platform Administration'}).click();
    await page.getByRole('tab',{name:'Organizations'}).click();
    await capture('platform');
    for (const name of ['Platform users','System operations','Platform overview']) {
      await page.getByRole('tab',{name}).click();
      await expect(page.getByRole('tab',{name})).toHaveAttribute('aria-selected','true');
    }
    await page.getByRole('button',{name:'My profile'}).click();
    await page.getByLabel('Display name').waitFor();
    await capture('profile');
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await expect(page.getByRole('button',{name:'My profile'})).toBeFocused();
  });
}

for (const theme of ['light','dark']) {
  test('organization switch confirms the new scope in ' + theme, async ({page}, info) => {
    test.skip(info.project.name !== 'desktop-chromium');
    const organizations = [{id:'one',name:'First Council',slug:'first'}, {id:'two',name:'Second Council',slug:'second'}];
    let active = organizations[0];
    await page.route('**/api/v1/auth/refresh', r => r.fulfill({json:{access_token:'fixture',csrf_token:'fixture'}}));
    await page.route('**/api/v1/platform/me', r => r.fulfill({json:{platform_roles:[],platform_permissions:[]}}));
    await page.route('**/api/v1/auth/me', r => r.fulfill({json:{
      user:{id:'fixture',email:'member@example.com'}, active_organization:active, organizations, roles:[], permissions:[],
    }}));
    await page.route('**/api/v1/auth/select-org', r => {
      expect(r.request().postDataJSON().organization_id).toBe('two');
      active = organizations[1];
      return r.fulfill({json:{access_token:'second-fixture',active_organization:active}});
    });
    await page.goto('/');
    if (theme === 'light') await page.getByRole('button',{name:'Use light theme'}).click();
    await page.getByRole('button',{name:'Switch organization'}).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();
    await audit(page, '../docs/v2/' + theme + '/audit-switch');
    await page.screenshot({path:'../docs/v2/'+theme+'/view-switch.png'});
    await dialog.getByRole('button',{name:'Switch',exact:true}).click();
    await expect(dialog).toHaveCount(0);
    await expect(page.getByText('Second Council',{exact:true})).toBeVisible();
    await expect(page.getByText('First Council',{exact:true})).toHaveCount(0);
    await page.getByRole('button',{name:'Switch organization'}).click();
    await dialog.getByRole('button',{name:/Provision New Organization/}).click();
    await page.getByRole('heading',{name:'Organization workspaces'}).waitFor();
    await audit(page, '../docs/v2/' + theme + '/audit-org-select');
    await page.screenshot({path:'../docs/v2/'+theme+'/view-org-select.png'});
    await page.getByRole('button',{name:'Back to workspace'}).click();
    await expect(page.getByText('Second Council',{exact:true})).toBeVisible();
  });
}

test('landing and support fit narrow screens in both themes', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto('/');
  for (const theme of ['light', 'dark']) {
    await page.getByRole('button', {name:'Use ' + theme + ' theme'}).click();
    await page.getByRole('link', {name:'Support'}).click();
    await expect(page.locator('#support')).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
});
