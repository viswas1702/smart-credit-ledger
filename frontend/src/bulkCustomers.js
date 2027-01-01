export const limit = 1000;

export function phoneKey(phone) {
  const number = phone.replace(/[\s()-]/g, "");
  return /^[6-9]\d{9}$/.test(number) ? "+91" + number : number;
}

export function parseLines(text) {
  return text.split(/\r?\n/).map(line => line.trim()).filter(Boolean).map(line => {
    const fields = line.split(/\s*[,;\t]\s*/);
    if (fields.length === 2) return { name: fields[0], phone: fields[1] };
    const match = line.match(/^(.*?)\s+[-–:]?\s*(\+?[\d(][\d\s()-]*)$/);
    if (match) return { name: match[1].trim(), phone: match[2] };
    if (/^\+?[\d\s()-]+$/.test(line)) return { name: "", phone: line };
    return { name: line, phone: "" };
  });
}

export function reviewRows(rows, known) {
  const seen = new Set();
  return rows.map(row => {
    const name = row.name.trim();
    const phone = row.phone.trim();
    const key = phoneKey(phone);
    let issue = "";
    if (!name && !phone) return { ...row, empty: true };
    if (!name) issue = "Missing name";
    else if ([...name].length > 120) issue = "Name too long";
    else if (!phone) issue = "Missing phone";
    else if (phone.length > 32 || !/^\+?\d{7,15}$/.test(phone.replace(/[\s()-]/g, ""))) issue = "Invalid phone";
    else if (known.has(key)) issue = "Already in book";
    else if (seen.has(key)) issue = "Repeated number";
    else seen.add(key);
    return { ...row, issue };
  });
}
