// Decimal blocks used by supported Indian scripts. Do not normalize identifiers.
export function anchors(text) {
  const months = ["जनवरी","फरवरी","मार्च","अप्रैल","मई","जून","जुलाई","अगस्त","सितंबर","अक्टूबर","नवंबर","दिसंबर"];
  const english = "January February March April May June July August September October November December".split(" ");
  let normalized = text.replace(/\p{Nd}/gu, d => {
    const n = d.codePointAt(0);
    const base = [0x966,0x9e6,0xa66,0xae6,0xb66,0xbe6,0xc66,0xce6,0xd66,0x660,0x6f0].find(b => n>=b && n<b+10);
    return base ? String(n-base) : d;
  }).replace(/[–—−‑]/g,"-");
  months.forEach((month,i) => {
    normalized = normalized.replace(new RegExp("(\\d{1,2})\\s+(?:"+month+"|"+english[i]+"|"+english[i].slice(0,3)+")[ ,]+(\\d{4})","gi"),(_,day,y) => day+"/"+(i+1)+"/"+y);
  });
  normalized = normalized.replace(/(?<!\d)(\d{4}|\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{1,2})(?!\d)/g,(raw,a,m,c) => {
    if (a.length !== 4 && c.length !== 4) return raw;
    const [y,d] = a.length === 4 ? [a,c] : [c,a];
    return [y,m.padStart(2,"0"),d.padStart(2,"0")].join("-");
  });
  return (normalized.match(/\{\{[^{}]+\}\}|\p{Nd}+(?:[-/:.]\p{Nd}+)*/gu) || []).sort();
}
