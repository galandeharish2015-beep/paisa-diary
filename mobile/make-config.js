// Usage: VARIANT=user|admin APP_URL=https://you.pythonanywhere.com node make-config.js
const fs = require('fs');
const base = (process.env.APP_URL || '').replace(/\/+$/, '');
if (!/^https:\/\/[^/]+$/.test(base)) { console.error('APP_URL must look like https://name.pythonanywhere.com'); process.exit(1); }
const admin = process.env.VARIANT === 'admin';
fs.writeFileSync('capacitor.config.json', JSON.stringify({
  appId: admin ? 'com.paisadiary.admin' : 'com.paisadiary.app',
  appName: admin ? 'Paisa Diary Admin' : 'Paisa Diary',
  webDir: 'www',
  server: { url: base + (admin ? '/?admin=1' : '/'), allowNavigation: [new URL(base).host] },
  android: { allowMixedContent: false }
}, null, 2));
