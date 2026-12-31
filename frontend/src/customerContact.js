export function customerContact(phone, name, business, balancePaise) {
  const compact = phone.replace(/[\s()-]/g, "");
  // Local ten-digit numbers use India's country code.
  const international = /^[6-9]\d{9}$/.test(compact) ? "+91" + compact : compact;
  if (!/^\+[1-9]\d{7,14}$/.test(international)) return null;
  const amount = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" })
    .format(balancePaise / 100);
  const message = `Hello ${name}, this is a payment reminder from ${business}. Your outstanding balance is ${amount}. Please make the payment when possible. Thank you.`;
  const encoded = encodeURIComponent(message);
  return {
    call: "tel:" + international,
    whatsapp: "https://wa.me/" + international.slice(1) + "?text=" + encoded,
    sms: "sms:" + international + "?body=" + encoded,
  };
}
