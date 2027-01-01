export function parsePaise(value) {
  const amount = value.trim();
  if (!/^[0-9]{1,8}(\.[0-9]{1,2})?$/.test(amount)) return null;
  const [whole, fraction = ""] = amount.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}
