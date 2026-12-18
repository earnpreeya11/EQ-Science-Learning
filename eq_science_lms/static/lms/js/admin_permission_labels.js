(function () {
  const originalGettext = window.gettext;
  if (typeof originalGettext !== "function") {
    return;
  }

  const translations = {
    "Available %s": "รายการทั้งหมด: %s",
    'Choose %s by selecting them and then select the "Choose" arrow button.':
      "เลือก %s แล้วกดปุ่มลูกศรเพื่อเพิ่ม",
    "Type into this box to filter down the list of available %s.":
      "พิมพ์เพื่อค้นหา %s",
    "Filter": "ค้นหา",
    "Choose all %s": "เลือกทั้งหมด: %s",
    "Choose selected %s": "เพิ่มรายการที่เลือก: %s",
    "Remove selected %s": "นำรายการที่เลือกออก: %s",
    "Chosen %s": "รายการที่เลือก: %s",
    'Remove %s by selecting them and then select the "Remove" arrow button.':
      "เลือกรายการ %s แล้วกดปุ่มลูกศรเพื่อนำออก",
    "Type into this box to filter down the list of selected %s.":
      "พิมพ์เพื่อค้นหา %s ที่เลือกไว้",
    "(click to clear)": "(กดเพื่อล้าง)",
    "Remove all %s": "นำออกทั้งหมด: %s",
  };

  window.gettext = function (message) {
    return Object.prototype.hasOwnProperty.call(translations, message)
      ? translations[message]
      : originalGettext(message);
  };
})();
