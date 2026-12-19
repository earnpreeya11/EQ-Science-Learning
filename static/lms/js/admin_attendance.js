(function () {
  const table = document.getElementById("attendance-table");
  const rowsContainer = document.getElementById("attendance-rows");
  const countElement = document.getElementById("attendance-result-count");
  const toast = document.getElementById("attendance-toast");

  if (!table || !rowsContainer || !countElement || !toast) {
    return;
  }

  const feedUrl = table.dataset.feedUrl;
  const knownIds = new Set(
    Array.from(rowsContainer.querySelectorAll("tr[data-session-id]")).map(function (row) {
      return row.dataset.sessionId;
    })
  );
  let toastTimeout;

  function makeCell(value, field) {
    const cell = document.createElement("td");
    cell.dataset.field = field;
    cell.textContent = value;
    return cell;
  }

  function makeRow(session) {
    const row = document.createElement("tr");
    row.dataset.sessionId = session.id;
    row.dataset.status = session.status;
    row.dataset.startIso = session.start_iso;
    row.dataset.active = session.status === "in_progress" ? "true" : "false";

    row.appendChild(makeCell(session.student_code, "student_code"));
    row.appendChild(makeCell(session.student_name, "student_name"));

    const courseCell = document.createElement("td");
    courseCell.dataset.field = "course_level";
    const course = document.createElement("strong");
    course.textContent = session.course_name;
    const level = document.createElement("span");
    level.className = "attendance-table__muted";
    level.textContent = session.level_name;
    courseCell.appendChild(course);
    courseCell.appendChild(document.createElement("br"));
    courseCell.appendChild(level);
    row.appendChild(courseCell);

    row.appendChild(makeCell("คาบ " + session.period_number, "period_number"));
    row.appendChild(makeCell(session.start_time, "start_time"));
    row.appendChild(makeCell(session.stop_time || "—", "stop_time"));

    const durationCell = makeCell(
      session.status === "in_progress" ? "กำลังนับ…" : session.duration,
      "duration"
    );
    durationCell.className = "attendance-duration";
    row.appendChild(durationCell);

    const statusCell = document.createElement("td");
    statusCell.dataset.field = "status";
    const badge = document.createElement("span");
    badge.className = "attendance-badge attendance-badge--" + session.status;
    badge.textContent = session.status_label;
    statusCell.appendChild(badge);
    row.appendChild(statusCell);

    return row;
  }

  function showToast(session) {
    toast.querySelector(".attendance-toast__title").textContent =
      session.student_name + " เข้าเรียนแล้ว";
    toast.querySelector(".attendance-toast__detail").textContent =
      session.course_name + " · เลเวล " + session.level_name + " · คาบ " + session.period_number;
    toast.querySelector(".attendance-toast__time").textContent =
      "เริ่มเวลา " + session.start_time + " น.";
    toast.hidden = false;
    window.clearTimeout(toastTimeout);
    toastTimeout = window.setTimeout(function () {
      toast.hidden = true;
    }, 5000);
  }

  function updateActiveDurations() {
    const now = Date.now();
    rowsContainer.querySelectorAll('tr[data-active="true"]').forEach(function (row) {
      const start = Date.parse(row.dataset.startIso);
      if (Number.isNaN(start)) {
        return;
      }
      const totalMinutes = Math.max(0, Math.floor((now - start) / 60000));
      const hours = Math.floor(totalMinutes / 60);
      const minutes = totalMinutes % 60;
      const duration = hours
        ? hours + " ชม. " + String(minutes).padStart(2, "0") + " น."
        : minutes + " น.";
      const cell = row.querySelector('[data-field="duration"]');
      if (cell) {
        cell.textContent = duration;
      }
    });
  }

  async function refreshAttendance() {
    const url = new URL(feedUrl, window.location.href);
    const currentParams = new URLSearchParams(window.location.search);
    currentParams.forEach(function (value, key) {
      url.searchParams.set(key, value);
    });

    try {
      const response = await fetch(url, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
      });
      if (!response.ok) {
        throw new Error("Attendance refresh failed with status " + response.status);
      }
      const data = await response.json();
      if (data.error) {
        countElement.textContent = data.error;
        return;
      }

      countElement.textContent =
        "แสดง " + data.rows.length + " จาก " + data.total + " รายการ (อัปเดตอัตโนมัติทุก 10 วินาที)";
      const firstNewSession = data.rows.find(function (session) {
        return !knownIds.has(String(session.id));
      });
      data.rows.forEach(function (session) {
        knownIds.add(String(session.id));
      });
      rowsContainer.replaceChildren();
      if (data.rows.length) {
        data.rows.forEach(function (session) {
          rowsContainer.appendChild(makeRow(session));
        });
      } else {
        const emptyRow = document.createElement("tr");
        emptyRow.className = "attendance-table__empty";
        const emptyCell = document.createElement("td");
        emptyCell.colSpan = 8;
        emptyCell.textContent = "ไม่พบรายการเข้าเรียนในช่วงวันที่และตัวกรองที่เลือก";
        emptyRow.appendChild(emptyCell);
        rowsContainer.appendChild(emptyRow);
      }
      if (firstNewSession) {
        showToast(firstNewSession);
      }
      updateActiveDurations();
    } catch (error) {
      console.error("ไม่สามารถอัปเดตบันทึกการเข้าเรียนได้", error);
    }
  }

  toast.querySelector(".attendance-toast__close").addEventListener("click", function () {
    toast.hidden = true;
    window.clearTimeout(toastTimeout);
  });

  updateActiveDurations();
  window.setInterval(updateActiveDurations, 1000);
  window.setInterval(refreshAttendance, 10000);
})();
