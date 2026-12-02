const assert=require('node:assert/strict');
const fs=require('node:fs');
const app=fs.readFileSync('static/app.js','utf8');
const css=fs.readFileSync('static/moai-premium.css','utf8');
const html=fs.readFileSync('static/index.html','utf8');
assert.ok(app.includes("copy.title='Скопировать ответ'"),'Copy response action must remain');
assert.ok(app.includes("['Полезно',1,'thumbup']")&&app.includes("['Не помогло',-1,'thumbdown']"),'Feedback actions must remain');
assert.ok(app.includes("edit.onclick=()=>setMessageEdit(messageId,content)"),'Editing own prompt must remain');
assert.ok(!app.includes('user-memory-action')&&!app.includes("textContent='В память'"),'Manual save-to-memory action must be removed; automatic memory remains');
assert.ok(app.includes('function saveStylePreset')&&app.includes('function applyStylePreset'),'Custom communication styles must be manageable');
assert.ok(app.includes('function showDocumentLibrary')&&html.includes('documentLibraryOverlay'),'Private document library UI must remain available');
assert.ok(!app.includes('appendGeneratedImage')&&app.includes('followup-suggestions'),'Image generation UI must be removed while contextual follow-ups remain');
for(const removed of ["suggestions.className='quick-suggestions'","modeButton.className='secondary response-mode-action'","rememberUser.onclick"])assert.ok(!app.includes(removed),'Removed action still present: '+removed);
assert.ok(app.includes('syncVisibleViewport'),'Visual viewport synchronization must remain enabled');
assert.ok(css.includes('body.keyboard-open #liquidGlassDock{display:none!important'),'Dock must yield while the mobile keyboard is open');
assert.ok(css.includes('body.keyboard-open #app .main .composer{margin-bottom:8px!important'),'Composer must use a compact keyboard-open margin');
assert.ok(/app\.js\?v=\d+/.test(html),'JS cache version must be present and versioned');
console.log('Mobile composer overlap and toolbar cleanup tests passed');

assert.ok(app.includes('window.SpeechRecognition||window.webkitSpeechRecognition'),'Speech recognition must use standard and Safari-prefixed APIs');
assert.ok(app.includes('async function toggleDictationFallback()'), 'Unsupported browsers must have a dedicated server transcription fallback');
assert.ok(app.includes('async function toggleAudioRecording()'), 'Audio-message recording must use its own recorder');
assert.ok(app.includes('dictationRecorder') && app.includes('mediaRecorder'), 'Dictation and audio messages must use independent recorder state');
assert.ok(app.includes("toggleAudioRecording('message')"),'Audio-message recording must remain separate from dictation');
assert.ok(app.includes("api('/api/transcribe'"),'Recorded dictation must be transcribed through the authenticated backend');
assert.ok(html.includes('data-media-action="record-audio"'),'Audio-message recording must have a separate UI action');
assert.ok(css.includes('.voice-status')&&css.includes('.voice-wave'),'Voice UI must expose live status and waveform');
console.log('Voice system separation and fallback tests passed');

assert.ok(!html.includes('onclick="startVoiceInput()"'),'Voice button must not trigger duplicate inline and registered click handlers');

assert.ok(app.includes("service-not-allowed")&&app.includes("fallbackAfterEnd"),'Unavailable browser speech services must switch to server transcription after recognition ends');
assert.ok(app.includes("microphoneErrorMessage")&&app.includes("NotReadableError"),'Microphone failures must expose actionable device and permission diagnostics');
assert.ok(app.includes("window.isSecureContext"),'Microphone access must require a secure browser context');
console.log('Mobile microphone fallback and diagnostics tests passed');
