const { test, expect } = require('@playwright/test');

async function mockBackend(page) {
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    let body = {};
    if (path === '/api/me') body = { username: 'qa_test_user' };
    else if (path === '/api/settings') body = {
      theme: 'dark', agent: 'anna', response_tone: 'natural',
      explanation_level: 'normal', nickname: '', about: '',
      custom_instructions: '', response_style: 'friendly',
      response_length: 'balanced', use_emojis: true, proactive: true,
      web_search_enabled: true, onboarding_completed: true
    };
    else if (path === '/api/chats') body = [];
    else if (path.startsWith('/api/chats/')) body = {
      chat: { id: 1, title: 'QA chat', agent: 'anna' }, messages: [], has_more: false
    };
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });
}

test.beforeEach(async ({ page }) => {
  await mockBackend(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.locator('#app')).toBeVisible({ timeout: 10000 });
  await expect(page.locator('#liquidGlassDock')).toBeVisible();
});

test('gallery opens as a full-screen destination', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await expect(page.locator('#app')).toHaveClass(/archive-view/);
  await expect(page.locator('.main')).toBeHidden();
  const box = await page.locator('#sidebar').boundingBox();
  expect(box.width).toBeGreaterThanOrEqual(380);
  await page.locator('#sidebar .drawer-close').click();
  await expect(page.locator('#app')).not.toHaveClass(/archive-view/);
});

test('settings opens as a full-screen page and can return to chat', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingsOverlay')).toBeVisible();
  const box = await page.locator('.settings-panel').boundingBox();
  expect(box.width).toBeGreaterThanOrEqual(380);
  expect(box.height).toBeGreaterThanOrEqual(780);
  await page.locator('#liquidGlassDock [data-view="chat"]').click();
  await expect(page.locator('#settingsOverlay')).toBeHidden();
});

test('mobile keyboard keeps the dock available without covering the composer', async ({ page }) => {
  await page.locator('#prompt').focus();
  await expect(page.locator('#app')).toHaveClass(/keyboard-open/);
  await expect(page.locator('#liquidGlassDock')).toBeVisible();
  await page.locator('#prompt').blur();
  await expect(page.locator('#app')).not.toHaveClass(/keyboard-open/);
});

test('login logo is compact and visible on dark background', async ({ page }) => {
  await page.evaluate(() => {
    document.querySelector('#app').classList.add('hidden');
    document.querySelector('#auth').classList.remove('hidden');
  });
  const logo = page.locator('#auth .brand-logo img.brand-logo-dark');
  await expect(logo).toBeVisible();
  const box = await logo.boundingBox();
  expect(box.width).toBeLessThanOrEqual(150);
  expect(box.height).toBeLessThanOrEqual(50);
});

test('desktop gallery and settings use the same full-page visual system', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await expect(page.locator('#app')).toHaveClass(/archive-view/);
  let box = await page.locator('#sidebar').boundingBox();
  expect(box.width).toBeGreaterThanOrEqual(1400);
  await page.locator('#sidebar .drawer-close').click();
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingsOverlay')).toBeVisible();
  box = await page.locator('.settings-panel').boundingBox();
  expect(box.width).toBeGreaterThanOrEqual(720);
  expect(box.width).toBeLessThanOrEqual(880);
  await page.locator('#liquidGlassDock [data-view="chat"]').click();
  await expect(page.locator('#settingsOverlay')).toBeHidden();
});


test('switching dock destinations closes every previous overlay and drawer', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingsOverlay')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await expect(page.locator('#settingsOverlay')).toBeHidden();
  await expect(page.locator('#sidebar')).toHaveClass(/mobile-open/);
  await page.locator('#sidebar .archive-memory').click();
  await expect(page.locator('#memoryOverlay')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="chat"]').click();
  await expect(page.locator('#memoryOverlay')).toBeHidden();
  await expect(page.locator('#sidebar')).not.toHaveClass(/mobile-open/);
});

test('configure is a single unified settings page with memory shortcut', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('[data-settings-tab]')).toHaveCount(0);
  await expect(page.locator('#settingFriendliness')).toBeVisible();
  await expect(page.locator('#settingEnthusiasm')).toBeVisible();
  await expect(page.locator('#settingInstructions')).toBeVisible();
  await expect(page.locator('#settingLocationEnabled')).toBeVisible();
  await expect(page.locator('.settings-memory-card')).toBeVisible();
  await expect(page.locator('#settingMemoryEnabled')).toBeVisible();
  await expect(page.locator('.settings-memory-card')).toContainText('Управление воспоминаниями');
});


test('personalization controls are interactive and submitted to the account API', async ({ page }) => {
  let saved = null;
  page.on('request', request => {
    if (request.url().endsWith('/api/settings') && request.method() === 'PATCH') {
      saved = request.postDataJSON();
    }
  });
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await page.locator('#settingTone').selectOption('direct');
  await page.locator('#settingLength').selectOption('concise');
  await page.locator('#settingExplanation').selectOption('simple');
  await page.locator('#settingInstructions').fill('Отвечай кратко и сначала предлагай лучший вариант.');
  await page.locator('#settingPersonalityEmojis').evaluate(el => { el.value = '0'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.locator('#settingsOverlay button[type="submit"]').click();
  await expect.poll(() => saved).not.toBeNull();
  expect(saved.response_tone).toBe('direct');
  expect(saved.response_length).toBe('concise');
  expect(saved.explanation_level).toBe('simple');
  expect(saved.custom_instructions).toContain('лучший вариант');
  expect(saved.personality_emojis).toBe(0);
  expect(saved.personality_friendliness).toBe(70);
  await expect(page.locator('#settingsStatus')).toContainText('Сохранено');
});


test('premium design system loads last and keeps the dock visible', async ({ page }) => {
  const premium = page.locator('link[href*="moai-premium.css"]');
  await expect(premium).toHaveCount(1);
  await expect(page.locator('link[rel="stylesheet"]')).toHaveCount(1);
  await expect(page.locator('link[href*="app.css"], link[href*="app-experience.css"]')).toHaveCount(0);
  const loaded = await premium.evaluate(link => link.sheet !== null);
  expect(loaded).toBe(true);
  const dockDisplay = await page.locator('#liquidGlassDock').evaluate(el => getComputedStyle(el).display);
  expect(dockDisplay).toBe('flex');
  const radius = await page.locator('#liquidGlassDock').evaluate(el => getComputedStyle(el).borderRadius);
  expect(radius).not.toBe('0px');
});


test('dock contains chat, gallery and configure; history remains accessible from chat', async ({ page }) => {
  await expect(page.locator('#liquidGlassDock [data-view="chat"]')).toHaveCount(1);
  await expect(page.locator('#liquidGlassDock [data-view="gallery"]')).toHaveCount(1);
  await expect(page.locator('#liquidGlassDock [data-view="archive"]')).toHaveCount(0);
  await expect(page.locator('#liquidGlassDock [data-view="settings"]')).toContainText('Настроить');
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await expect(page.locator('#app')).toHaveClass(/archive-view/);
  await expect(page.locator('#chatList')).toBeHidden();
  await expect(page.locator('#moaiGalleryScreen')).not.toHaveClass(/experience-hidden/);
  await page.locator('#archiveTabs [data-archive-tab="chats"]').click();
  await expect(page.locator('#chatList')).toBeVisible();
  await expect(page.locator('#moaiGalleryScreen')).toHaveClass(/experience-hidden/);
  await page.locator('#sidebar .drawer-close').click();
  await expect(page.locator('#app')).not.toHaveClass(/archive-view/);
  await page.locator('#openHistoryBtn').click();
  await expect(page.locator('#app')).toHaveClass(/archive-view/);
  await expect(page.locator('#chatList')).toBeVisible();
  await page.locator('#sidebar .drawer-close').click();
});

test('photo and video attachments share one gallery with working filters', async ({ page }) => {
  await page.locator('#galleryMediaInput').evaluate(input => {
    const image = new File(['image'], 'photo.jpg', { type: 'image/jpeg' });
    const video = new File(['video'], 'clip.mp4', { type: 'video/mp4' });
    const transfer = new DataTransfer();
    transfer.items.add(image);
    transfer.items.add(video);
    Object.defineProperty(input, 'files', { configurable: true, value: transfer.files });
    input.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await page.locator('#archiveTabs [data-archive-tab="media"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(2);
  await expect(page.locator('#moaiGalleryGrid')).toContainText('Фото');
  await expect(page.locator('#moaiGalleryGrid')).toContainText('Видео');
  await page.locator('[data-gallery-filter="image"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(1);
  await expect(page.locator('#moaiGalleryGrid')).toContainText('photo.jpg');
  await page.locator('[data-gallery-filter="video"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(1);
  await expect(page.locator('#moaiGalleryGrid')).toContainText('clip.mp4');
  await page.waitForTimeout(150);
  await page.reload();
  await expect(page.locator('#app')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await page.locator('#archiveTabs [data-archive-tab="media"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(2);
  await expect(page.locator('#moaiGalleryGrid')).toContainText('photo.jpg');
  await expect(page.locator('#moaiGalleryGrid')).toContainText('clip.mp4');
  let activeUser='qa_test_user';
  await page.route('**/api/me',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({username:activeUser})}));
  activeUser='another_account';
  await page.reload();
  await expect(page.locator('#app')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(0);
  activeUser='qa_test_user';
  await page.reload();
  await expect(page.locator('#app')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(2);
});

test('agent switcher persists selection and keeps all media exclusive to Anna', async ({ page }) => {
  let savedAgent = null;
  await page.route('**/api/settings', async route => {
    if (route.request().method() === 'PATCH') {
      savedAgent = route.request().postDataJSON().agent;
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ settings: { agent: savedAgent, theme: 'dark' } }) });
    } else {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({
        theme: 'dark', agent: 'anna', response_tone: 'natural', explanation_level: 'normal',
        nickname: '', about: '', custom_instructions: '', response_style: 'friendly',
        response_length: 'balanced', use_emojis: true, proactive: true,
        web_search_enabled: true, onboarding_completed: true
      }) });
    }
  });
  await page.locator('#galleryMediaInput').evaluate(input => {
    const file = new File(['anna image'], 'anna-photo.jpg', { type: 'image/jpeg' });
    const transfer = new DataTransfer();transfer.items.add(file);
    Object.defineProperty(input, 'files', { configurable: true, value: transfer.files });
    input.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(1);
  await page.locator('#agentBadge').click();
  await page.locator('#agentMenu [data-agent="mark"]').click();
  await expect.poll(() => savedAgent).toBe('mark');
  await expect(page.locator('#agentBadge')).toContainText('Марк');
  await expect(page.locator('#composerAgentCaption')).toContainText('текстовый режим');
  await expect(page.locator('.composer .media-picker')).toBeHidden();
  await expect(page.locator('#photoAttachBtn')).toBeHidden();
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await expect(page.locator('#moaiGalleryScreen')).not.toHaveClass(/experience-hidden/);
  await expect(page.locator('#galleryDescription')).toContainText('Режим просмотра');
  await expect(page.locator('#galleryAddBtn')).toBeHidden();
  await expect(page.locator('#galleryClearBtn')).toBeHidden();
  await expect(page.locator('.moai-gallery-remove')).toBeHidden();
  await page.locator('#galleryMediaInput').evaluate(input => {
    const file = new File(['mark image'], 'mark-photo.jpg', { type: 'image/jpeg' });
    const transfer = new DataTransfer();transfer.items.add(file);
    Object.defineProperty(input, 'files', { configurable: true, value: transfer.files });
    input.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(1);
  await expect(page.locator('#moaiGalleryGrid')).toContainText('anna-photo.jpg');
  await expect(page.locator('#moaiGalleryGrid')).not.toContainText('mark-photo.jpg');
  await page.locator('#liquidGlassDock [data-view="chat"]').click();
  await page.locator('#agentBadge').click();
  await page.locator('#agentMenu [data-agent="anna"]').click();
  await expect.poll(() => savedAgent).toBe('anna');
  await expect(page.locator('#agentBadge')).toContainText('Анна');
  await expect(page.locator('.composer .media-picker')).toBeVisible();
  await expect(page.locator('#composerAgentCaption')).toContainText('фото и видео');
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await expect(page.locator('#galleryAddBtn')).toBeVisible();
  await expect(page.locator('#galleryClearBtn')).toBeVisible();
  await expect(page.locator('.moai-gallery-remove')).toBeVisible();
});

test('legacy archive open always resets the destination to chat history', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await page.locator('#archiveTabs [data-archive-tab="media"]').click();
  await expect(page.locator('#moaiGalleryScreen')).not.toHaveClass(/experience-hidden/);
  await page.evaluate(() => window.toggleHistory(true));
  await expect(page.locator('#archiveTabs [data-archive-tab="chats"]')).toHaveAttribute('aria-current', 'page');
  await expect(page.locator('#chatList')).not.toHaveClass(/experience-hidden/);
  await expect(page.locator('#moaiGalleryScreen')).toHaveClass(/experience-hidden/);
});


test('composer has a compact plus menu and supports text files', async ({ page }) => {
  await expect(page.locator('.composer-toolbar #agentBadge')).toBeVisible();
  await expect(page.locator('.composer-input-row #photoAttachBtn')).toBeVisible();
  await expect(page.locator('.composer-input-row #prompt')).toBeVisible();
  await expect(page.locator('.composer-input-row #voiceBtn')).toBeVisible();
  await expect(page.locator('.composer-input-row #sendBtn')).toBeVisible();
  await page.locator('#photoAttachBtn').click();
  await expect(page.locator('#mediaMenu [role="menuitem"]')).toHaveCount(3);
  await expect(page.locator('#mediaMenu')).toContainText('Камера');
  await expect(page.locator('#mediaMenu')).toContainText('Фотографии');
  await expect(page.locator('#mediaMenu')).toContainText('Файлы');
  await page.locator('#fileInput').setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('Ключевой контекст из файла') });
  await expect(page.locator('#prompt')).toHaveValue(/Ключевой контекст из файла/);
});


test('photo picker accepts video and media controls stay Anna-only', async ({ page }) => {
  await expect(page.locator('#galleryInput')).toHaveAttribute('accept', /video/);
  await page.locator('#agentBadge').click();
  await page.locator('#agentMenu [data-agent="mark"]').click();
  await expect(page.locator('.composer .media-picker')).toBeHidden();
  await page.locator('#agentBadge').click();
  await page.locator('#agentMenu [data-agent="anna"]').click();
  await expect(page.locator('.composer .media-picker')).toBeVisible();
});


test('gallery and Configure expose the new premium grouping', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="gallery"]').click();
  await expect(page.locator('.archive-eyebrow')).toBeVisible();
  await expect(page.locator('.archive-list-heading')).toContainText('Медиафайлы');
  await page.locator('#archiveTabs [data-archive-tab="chats"]').click();
  await expect(page.locator('.archive-list-heading')).toContainText('Недавние чаты');
  await page.locator('#archiveTabs [data-archive-tab="media"]').click();
  await expect(page.locator('#moaiGalleryScreen')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('.settings-eyebrow')).toBeVisible();
  await expect(page.locator('.settings-personality-card')).toBeVisible();
  await expect(page.locator('.settings-behavior-card')).toBeVisible();
  await expect(page.locator('#settingInstructions')).toBeVisible();
  await expect(page.locator('#experienceAppearance')).toBeVisible();
});

test('browser geolocation is opt-in and saved only after permission', async ({ page }) => {
  await page.context().grantPermissions(['geolocation']);
  await page.context().setGeolocation({ latitude: 55.7522, longitude: 37.6156 });
  let saved = null;
  page.on('request', request => {
    if (request.url().endsWith('/api/settings') && request.method() === 'PATCH') saved = request.postDataJSON();
  });
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await page.locator('#settingLocationEnabled').check();
  await expect(page.locator('#locationStatus')).toContainText('Доступ разрешён');
  await page.locator('#settingsOverlay button[type="submit"]').click();
  await expect.poll(() => saved).not.toBeNull();
  expect(saved.location_enabled).toBe(true);
  expect(saved.location_lat).toBe(55.752);
  expect(saved.location_lon).toBe(37.616);
});
