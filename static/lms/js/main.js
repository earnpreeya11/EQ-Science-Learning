// main.js — สคริปต์พื้นฐานที่ใช้ร่วมกันทุกหน้า (เมนูมือถือ + Modal)

// ---- Modal (เช่น "สมัครเรียน") — เป็นฟังก์ชัน global เพราะเรียกจาก onclick ใน template ----
function openModal(id) {
  var el = document.getElementById(id);
  if (el) {
    el.classList.add("is-open");
    document.body.style.overflow = "hidden";
  }
}

function closeModal(id) {
  var el = document.getElementById(id);
  if (el) {
    el.classList.remove("is-open");
    document.body.style.overflow = "";
  }
}

document.addEventListener("keydown", function (e) {
  if (e.key === "Escape") {
    document.querySelectorAll(".modal-overlay.is-open").forEach(function (el) {
      el.classList.remove("is-open");
    });
    document.body.style.overflow = "";
  }
});

document.addEventListener("DOMContentLoaded", function () {
  var toggle = document.getElementById("navToggle");
  var nav = document.getElementById("mainNav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      nav.classList.toggle("is-open");
    });
  }
});
