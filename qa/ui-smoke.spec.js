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
    else if (path === '/api/documents') body = { items: [] };
    else if (path === '/api/styles') body = { styles: [], active_style_id: '' };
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

test('gallery is embedded in Configure rather than a top-level destination', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingsOverlay')).toBeVisible();
  await expect(page.locator('#moaiGalleryScreen')).toBeVisible();
});

test('settings opens as a full-screen page and can return to chat', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingsOverlay')).toBeVisible();
  const box = await page.locator('#settingsOverlay .settings-panel').boundingBox();
  expect(box.width).toBeGreaterThanOrEqual(380);
  expect(box.height).toBeGreaterThanOrEqual(780);
  await page.locator('#liquidGlassDock [data-view="chat"]').click();
  await expect(page.locator('#settingsOverlay')).toBeHidden();
});

test('mobile keyboard hides the dock and keeps every composer control in the visible viewport', async ({ page }) => {
  const initialHeight = await page.evaluate(() => window.visualViewport.height);
  await page.evaluate(() => {
    const viewport = window.visualViewport;
    Object.defineProperty(viewport, 'height', { configurable: true, value: 430 });
    document.querySelector('#prompt').focus();
    viewport.dispatchEvent(new Event('resize'));
  });
  await expect(page.locator('#app')).toHaveClass(/keyboard-open/);
  await expect(page.locator('#liquidGlassDock')).toBeHidden();
  const composer = await page.locator('#chatForm').boundingBox();
  const visibleHeight = await page.evaluate(() => window.visualViewport.height);
  expect(composer).not.toBeNull();
  expect(composer.y + composer.height).toBeLessThanOrEqual(visibleHeight + 1);
  for (const selector of ['#photoAttachBtn', '#agentBadge', '#voiceBtn', '#sendBtn']) {
    const control = await page.locator(selector).boundingBox();
    expect(control).not.toBeNull();
    expect(control.y).toBeGreaterThanOrEqual(composer.y);
    expect(control.y + control.height).toBeLessThanOrEqual(composer.y + composer.height + 1);
  }
  await page.locator('#prompt').blur();
  await page.evaluate(height => {
    const viewport = window.visualViewport;
    Object.defineProperty(viewport, 'height', { configurable: true, value: height });
    viewport.dispatchEvent(new Event('resize'));
  }, initialHeight);
  await expect(page.locator('#app')).not.toHaveClass(/keyboard-open/);
  await expect(page.locator('#liquidGlassDock')).toBeVisible();
});



test('document library opens on mobile and exposes upload and search controls', async ({ page }) => {
  await page.locator('#openHistoryBtn').click();
  await expect(page.locator('#sidebar')).toBeVisible();
  await page.getByRole('button', { name: /Библиотека документов|Document library/ }).click();
  await expect(page.locator('#documentLibraryOverlay')).toBeVisible();
  await expect(page.locator('#libraryDocumentInput')).toHaveAttribute('accept', /pdf/);
  await expect(page.locator('#librarySearchQuery')).toBeVisible();
  await expect(page.locator('#askLibraryDocuments')).toBeDisabled();
  const panel = await page.locator('.document-library-panel').boundingBox();
  expect(panel.width).toBeGreaterThanOrEqual(380);
  expect(panel.height).toBeGreaterThanOrEqual(780);
  await page.locator('#documentLibraryOverlay button[aria-label="Закрыть библиотеку"]').click();
  await expect(page.locator('#documentLibraryOverlay')).toBeHidden();
});

test('saved communication styles expose format, formality and preset controls', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingFormat')).toBeVisible();
  await expect(page.locator('#settingFormality')).toBeVisible();
  await expect(page.locator('#stylePreset')).toBeVisible();
  await expect(page.getByRole('button', { name: /Сохранить как стиль|Save as style/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Обновить выбранный|Update selected/ })).toBeVisible();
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

test('desktop Configure and Profile use the same premium full-page system', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingsOverlay')).toBeVisible();
  let box = await page.locator('#settingsOverlay .settings-panel').boundingBox();
  expect(box.width).toBeGreaterThanOrEqual(720);
  expect(box.width).toBeLessThanOrEqual(880);
  await page.locator('#liquidGlassDock [data-view="profile"]').click();
  await expect(page.locator('#settingsOverlay')).toBeHidden();
  await expect(page.locator('#profileOverlay')).toBeVisible();
  box = await page.locator('#profileOverlay .profile-panel').boundingBox();
  expect(box.width).toBeGreaterThanOrEqual(650);
  expect(box.width).toBeLessThanOrEqual(820);
});

test('switching Chat, Configure and Profile closes previous overlays', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingsOverlay')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="profile"]').click();
  await expect(page.locator('#settingsOverlay')).toBeHidden();
  await expect(page.locator('#profileOverlay')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="chat"]').click();
  await expect(page.locator('#profileOverlay')).toBeHidden();
  await page.locator('#openHistoryBtn').click();
  await expect(page.locator('#app')).toHaveClass(/archive-view/);
  await page.locator('#sidebar .archive-memory').click();
  await expect(page.locator('#memoryOverlay')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#memoryOverlay')).toBeHidden();
  await expect(page.locator('#settingsOverlay')).toBeVisible();
});

test('Configure contains personality, location, memory and app settings but no account controls', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('[data-settings-tab]')).toHaveCount(0);
  await expect(page.locator('#settingFriendliness')).toBeVisible();
  await expect(page.locator('#settingEnthusiasm')).toBeVisible();
  await expect(page.locator('#settingInstructions')).toBeVisible();
  await expect(page.locator('#settingLocationEnabled')).toBeVisible();
  await expect(page.locator('.settings-memory-card')).toBeVisible();
  await expect(page.locator('#settingMemoryEnabled')).toBeVisible();
  await expect(page.locator('.settings-memory-card')).toContainText('Управление воспоминаниями');
  await expect(page.locator('#settingsOverlay #accountControls')).toHaveCount(0);
  await expect(page.locator('#settingsOverlay .settings-account-card')).toHaveCount(0);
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



test('Profile contains account data only; Configure contains no account controls', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="profile"]').click();
  await expect(page.locator('#profileOverlay')).toBeVisible();
  await expect(page.locator('#accountIdentity')).toContainText('qa_test_user');
  await expect(page.locator('#profileAccountId')).toContainText('ID аккаунта');
  await expect(page.locator('#accountControls')).toBeVisible();
  await expect(page.locator('#profileOverlay #settingFriendliness')).toHaveCount(0);
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#profileOverlay')).toBeHidden();
  await expect(page.locator('#settingsOverlay #accountControls')).toHaveCount(0);
  await expect(page.locator('#settingsOverlay #settingFriendliness')).toBeVisible();
});

test('registration no longer displays Terms or Privacy links', async ({ page }) => {
  await page.evaluate(() => { document.querySelector('#app').classList.add('hidden'); document.querySelector('#auth').classList.remove('hidden'); });
  await page.locator('#regTab').click();
  await expect(page.locator('#authBtn')).toContainText(/Создать аккаунт|Create account/);
  await expect(page.locator('#auth a[href="/terms"], #auth a[href="/privacy"]')).toHaveCount(0);
  await expect(page.locator('#registerFields')).toHaveCount(0);
});

test('Profile password change submits current and new password to account API', async ({ page }) => {
  let payload=null;
  await page.route('**/api/account/password',async route=>{
    payload=route.request().postDataJSON();
    await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({ok:true})});
  });
  await page.locator('#liquidGlassDock [data-view="profile"]').click();
  await page.locator('.profile-password-controls input[autocomplete="current-password"]').fill('strong-password-123');
  await page.locator('.profile-password-controls input[autocomplete="new-password"]').fill('new-strong-password-456');
  await page.locator('.profile-password-controls button').click();
  await expect.poll(()=>payload).not.toBeNull();
  expect(payload.current_password).toBe('strong-password-123');
  expect(payload.new_password).toBe('new-strong-password-456');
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


test('dock contains Chat Configure Profile; history and gallery remain accessible in context', async ({ page }) => {
  await expect(page.locator('#liquidGlassDock [data-view="chat"]')).toHaveCount(1);
  await expect(page.locator('#liquidGlassDock [data-view="settings"]')).toContainText(/Настроить|Configure/);
  await expect(page.locator('#liquidGlassDock [data-view="profile"]')).toContainText(/Профиль|Profile/);
  await expect(page.locator('#liquidGlassDock [data-view="gallery"], #liquidGlassDock [data-view="archive"]')).toHaveCount(0);
  await page.locator('#openHistoryBtn').click();
  await expect(page.locator('#chatList')).toBeVisible();
  await page.locator('#sidebar .drawer-close').click();
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#moaiGalleryScreen')).toBeVisible();
  await expect(page.locator('#galleryAddBtn')).toBeVisible();
});

test('photo and video attachments share one gallery inside Configure', async ({ page }) => {
  await page.locator('#galleryMediaInput').evaluate(input => {
    const image = new File(['image'], 'photo.jpg', { type: 'image/jpeg' });
    const video = new File(['video'], 'clip.mp4', { type: 'video/mp4' });
    const transfer = new DataTransfer();transfer.items.add(image);transfer.items.add(video);
    Object.defineProperty(input, 'files', { configurable: true, value: transfer.files });
    input.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(2);
  await expect(page.locator('#moaiGalleryGrid')).toContainText('Фото');
  await expect(page.locator('#moaiGalleryGrid')).toContainText('Видео');
  await page.locator('[data-gallery-filter="image"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(1);
  await expect(page.locator('#moaiGalleryGrid')).toContainText('photo.jpg');
  await page.locator('[data-gallery-filter="video"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(1);
  await expect(page.locator('#moaiGalleryGrid')).toContainText('clip.mp4');
  await page.waitForTimeout(150);await page.reload();
  await expect(page.locator('#app')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(2);
  let activeUser='qa_test_user';
  await page.route('**/api/me',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({username:activeUser})}));
  activeUser='another_account';await page.reload();
  await expect(page.locator('#app')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#moaiGalleryGrid .moai-gallery-card')).toHaveCount(0);
  activeUser='qa_test_user';await page.reload();
  await expect(page.locator('#app')).toBeVisible();
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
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
        theme: 'dark', agent: savedAgent || 'anna', response_tone: 'natural', explanation_level: 'normal',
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
  await expect(page.locator('.composer-agent-caption')).toHaveCount(0);
  await expect(page.locator('.composer .media-picker')).toBeVisible();
  await expect(page.locator('#photoAttachBtn')).toBeVisible();
  await expect(page.locator('#fileInput')).toBeDisabled();
  await expect(page.locator('#mediaMenu [data-media-action="files"]')).toBeHidden();
  await expect(page.locator('#galleryInput')).toHaveAttribute('accept', 'image/*');
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#moaiGalleryScreen')).toBeVisible();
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
  await expect(page.locator('.composer-agent-caption')).toHaveCount(0);
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#galleryAddBtn')).toBeVisible();
  await expect(page.locator('#galleryClearBtn')).toBeVisible();
  await expect(page.locator('.moai-gallery-remove')).toBeVisible();
});

test('chat history remains accessible without a Gallery dock destination', async ({ page }) => {
  await expect(page.locator('#liquidGlassDock [data-view="gallery"]')).toHaveCount(0);
  await page.locator('#openHistoryBtn').click();
  await expect(page.locator('#chatList')).toBeVisible();
  await page.locator('#sidebar .drawer-close').click();
  await expect(page.locator('#app')).not.toHaveClass(/archive-view/);
});

test('composer has a compact plus menu and supports text files', async ({ page }) => {
  await expect(page.locator('.composer-input-row #agentBadge')).toBeVisible();
  await expect(page.locator('.composer-input-row #photoAttachBtn')).toBeVisible();
  await expect(page.locator('.composer-input-row #prompt')).toBeVisible();
  await expect(page.locator('.composer-input-row #voiceBtn')).toBeVisible();
  await expect(page.locator('.composer-input-row #sendBtn')).toBeVisible();
  await page.locator('#photoAttachBtn').click();
  await expect(page.locator('#mediaMenu [role="menuitem"]')).toHaveCount(6);
  await expect(page.locator('#mediaMenu')).toContainText(/Камера|Camera/);
  await expect(page.locator('#mediaMenu')).toContainText(/Фотографии|Photos/);
  await expect(page.locator('#mediaMenu')).toContainText(/Видео|Video/);
  await expect(page.locator('#mediaMenu')).toContainText(/Файлы|Files/);
  await expect(page.locator('#mediaMenu')).toContainText(/Аудио|Audio/);
  await page.locator('#fileInput').setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('Ключевой контекст из файла') });
  await expect(page.locator('#prompt')).toHaveValue(/Ключевой контекст из файла/);
});


test('attachment menu gives Mark photos only and Anna full media access', async ({ page }) => {
  await page.locator('#agentBadge').click();
  await page.locator('#agentMenu [data-agent="mark"]').click();
  await expect(page.locator('#photoAttachBtn')).toBeVisible();
  await expect(page.locator('#galleryInput')).toHaveAttribute('accept', 'image/*');
  await expect(page.locator('#cameraInput')).toHaveAttribute('accept', 'image/*');
  await expect(page.locator('#fileInput')).toBeDisabled();
  await expect(page.locator('#mediaMenu [data-media-action="files"]')).toBeHidden();
  await page.locator('#photoAttachBtn').click();
  await expect(page.locator('#mediaMenu')).toBeVisible();
  await expect(page.locator('#mediaMenu [data-media-action="camera"]')).toBeVisible();
  await expect(page.locator('#mediaMenu [data-media-action="photos"]')).toBeVisible();
  await expect(page.locator('#mediaMenu [data-media-action="files"]')).toBeHidden();
  await page.locator('#photoAttachBtn').click();
  await page.locator('#agentBadge').click();
  await page.locator('#agentMenu [data-agent="anna"]').click();
  await expect(page.locator('#videoInput')).toHaveAttribute('accept', 'video/*');
  await expect(page.locator('#videoInput')).toBeEnabled();
  await expect(page.locator('#fileInput')).toBeEnabled();
  await page.locator('#photoAttachBtn').click();
  await expect(page.locator('#mediaMenu')).toBeVisible();
  await expect(page.locator('#mediaMenu [data-media-action="files"]')).toBeVisible();
});


test('Configure groups AI preferences, memory and the media gallery', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingsOverlay .settings-eyebrow')).toBeVisible();
  await expect(page.locator('.settings-personality-card')).toBeVisible();
  await expect(page.locator('.settings-behavior-card')).toBeVisible();
  await expect(page.locator('#settingInstructions')).toBeVisible();
  await expect(page.locator('#experienceAppearance')).toBeVisible();
  await expect(page.locator('#moaiGalleryScreen')).toBeVisible();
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


test('welcome suggestions populate the composer without sending prematurely', async ({ page }) => {
  await expect(page.locator('.welcome-prompts button')).toHaveCount(3);
  await page.locator('.welcome-prompts [data-prompt]').nth(1).click();
  await expect(page.locator('#prompt')).toHaveValue('Объясни мне сложную тему простыми словами');
  await expect(page.locator('#messages .msg.user')).toHaveCount(0);
});

test('settings save action stays visible above the Dock while Dock remains interactive', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingsOverlay')).toBeVisible();
  await expect(page.locator('.settings-category')).toHaveCount(5);
  const footer = page.locator('#settingsOverlay .settings-actions-fixed');
  await expect(footer).toBeVisible();
  await expect(footer.locator('button[type="submit"]')).toBeVisible();
  const footerBox = await footer.boundingBox();
  const dockBox = await page.locator('#liquidGlassDock').boundingBox();
  expect(footerBox.y + footerBox.height).toBeLessThan(dockBox.y);
  await page.locator('#liquidGlassDock [data-view="chat"]').click();
  await expect(page.locator('#settingsOverlay')).toBeHidden();
});

test('composer stays compact and fully visible on narrow mobile screens', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  const composer = page.locator('#chatForm');
  await expect(composer).toBeVisible();
  await expect(page.locator('#photoAttachBtn')).toBeVisible();
  await expect(page.locator('#prompt')).toBeVisible();
  await expect(page.locator('#voiceBtn')).toBeVisible();
  await expect(page.locator('#sendBtn')).toBeVisible();
  const box = await composer.boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(360);
});

test('agent menu supports keyboard navigation and keeps a compact selector', async ({ page }) => {
  const badge = page.locator('#agentBadge');
  await expect(badge).toContainText('Анна');
  await badge.click();
  const menu = page.locator('#agentMenu');
  await expect(menu).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await expect(page.locator('#agentMenu [data-agent="mark"]')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
  await expect(badge).toBeFocused();
});


test('attachment inputs remain programmatically clickable on iOS Safari', async ({ page }) => {
  for (const id of ['cameraInput', 'galleryInput', 'fileInput']) {
    const styles = await page.locator('#' + id).evaluate(el => ({
      display: getComputedStyle(el).display,
      position: getComputedStyle(el).position,
      width: el.getBoundingClientRect().width
    }));
    expect(styles.display).not.toBe('none');
    expect(styles.position).toBe('fixed');
    expect(styles.width).toBeLessThanOrEqual(1);
  }
  await page.locator('#photoAttachBtn').click();
  await expect(page.locator('#mediaMenu')).toBeVisible();
  await expect(page.locator('#mediaMenu [data-media-action="camera"]')).toBeVisible();
  await expect(page.locator('#mediaMenu [data-media-action="photos"]')).toBeVisible();
  await expect(page.locator('#mediaMenu [data-media-action="files"]')).toBeVisible();
});

test('iOS 26 glass layer preserves the three visible navigation icons and theme settings', async ({ page }) => {
  const sheet = page.locator('link[href*="moai-premium.css"]');
  await expect(sheet).toHaveCount(1);
  await expect(page.locator('link[rel="stylesheet"]')).toHaveCount(1);
  await expect(page.locator('link[href*="ios26-glass.css"]')).toHaveCount(0);
  await expect(sheet).toHaveAttribute('href', /v=37/);
  const dock = page.locator('#liquidGlassDock');
  const data = await dock.evaluate(el => ({
    display: getComputedStyle(el).display,
    radius: getComputedStyle(el).borderRadius,
    blur: getComputedStyle(el).backdropFilter,
    icons: [...el.querySelectorAll('button svg')].map(svg => {
      const box = svg.getBoundingClientRect();
      const style = getComputedStyle(svg);
      return { width: box.width, height: box.height, display: style.display, visibility: style.visibility, opacity: style.opacity };
    })
  }));
  expect(data.display).toBe('flex');
  expect(data.radius).not.toBe('0px');
  expect(data.blur).toContain('blur(');
  expect(data.icons).toHaveLength(3);
  for (const icon of data.icons) {
    expect(icon.width).toBeGreaterThanOrEqual(16);
    expect(icon.height).toBeGreaterThanOrEqual(16);
    expect(icon.display).not.toBe('none');
    expect(icon.visibility).toBe('visible');
    expect(Number(icon.opacity)).toBeGreaterThan(0);
  }
  await expect(page.locator('#themeToggle')).toHaveCount(0);
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  await expect(page.locator('#settingTheme')).toBeVisible();
  await page.locator('#settingTheme').selectOption('light');
  await page.locator('#settingsOverlay button[type="submit"]').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  await page.locator('#settingTheme').selectOption('dark');
  await page.locator('#settingsOverlay button[type="submit"]').click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
});

test('iPhone attachment popover stays on-screen above the composer', async ({ page }) => {
  await page.locator('#photoAttachBtn').click();
  const menu = page.locator('#mediaMenu');
  await expect(menu).toBeVisible();
  const box = await menu.boundingBox();
  const z = await menu.evaluate(el => Number(getComputedStyle(el).zIndex));
  expect(box).not.toBeNull();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(390);
  expect(box.y).toBeGreaterThanOrEqual(0);
  expect(box.y + box.height).toBeLessThanOrEqual(844);
  expect(z).toBeGreaterThanOrEqual(100);
});

test('Configure and Profile full-screen panels use translucent Liquid Glass materials', async ({ page }) => {
  await page.locator('#liquidGlassDock [data-view="settings"]').click();
  const settings = await page.locator('#settingsOverlay .settings-panel').evaluate(el => ({
    blur: getComputedStyle(el).backdropFilter,
    background: getComputedStyle(el).backgroundColor,
    border: getComputedStyle(el).borderTopWidth,
    radius: getComputedStyle(el).borderTopLeftRadius
  }));
  expect(settings.blur).toContain('blur(');
  expect(settings.background).not.toBe('rgb(9, 10, 15)');
  expect(settings.border).toBe('1px');
  expect(settings.radius).not.toBe('0px');
  await page.locator('#liquidGlassDock [data-view="profile"]').click();
  const profileBlur = await page.locator('#profileOverlay .profile-panel').evaluate(el => getComputedStyle(el).backdropFilter);
  expect(profileBlur).toContain('blur(');
});
