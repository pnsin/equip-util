// 앱을 브라우저로 열고, 잠들어 있으면 '깨우기' 버튼을 눌러 다시 켜질 때까지 기다림.
const { chromium } = require('playwright');
(async () => {
  const url = process.env.APP_URL;
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 90000 });
  await p.waitForTimeout(8000);
  const wake = p.getByRole('button', { name: /get this app back up/i });
  if (await wake.count()) {
    console.log('잠들어 있어서 깨움');
    await wake.first().click();
    await p.waitForTimeout(90000);  // 다시 켜지는 데 1분 남짓
  } else {
    console.log('깨어 있음');
  }
  // 앱 화면(iframe 안)이 뜨는지 확인: 로그인 화면이라도 뜨면 정상
  const ok = await p.waitForFunction(() => {
    const f = document.querySelector('iframe');
    try { return !!(f ? f.contentDocument : document).querySelector('[data-testid="stApp"]'); } catch (e) { return !!f; }
  }, null, { timeout: 120000 }).then(() => true).catch(() => false);
  console.log(ok ? '앱 화면 확인' : '앱 화면을 못 찾음');
  await p.waitForTimeout(20000);  // 접속을 잠시 유지
  await b.close();
  if (!ok) process.exit(1);
})();
