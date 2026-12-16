const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('https://data.un.org/Data.aspx?d=SNA&f=group_code%3a302%3bcountry_code%3a710', {timeout: 90000});
  await p.waitForTimeout(8000);
  const rows = await p.$$eval('tr', trs => trs.map(t => [...t.querySelectorAll('td')].map(td => td.innerText.trim())).filter(r => r.length > 5));
  console.log(JSON.stringify(rows.slice(0, 3)));
  console.log(JSON.stringify([...new Set(rows.map(r => r[2]))]));
  require('fs').writeFileSync('/tmp/zaf_rows.json', JSON.stringify(rows));
  await b.close();
})();
