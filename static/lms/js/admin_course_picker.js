(function () {
  const courseSelect = document.getElementById("course-picker-course");
  const levelSelect = document.getElementById("course-picker-level");

  if (!courseSelect || !levelSelect) {
    return;
  }

  const levelOptions = Array.from(levelSelect.options).slice(1);

  function updateLevels() {
    const courseId = courseSelect.value;
    levelOptions.forEach(function (option) {
      option.hidden = !courseId || option.dataset.courseId !== courseId;
    });
    levelSelect.value = "";
    levelSelect.disabled = !courseId;
  }

  courseSelect.addEventListener("change", updateLevels);
  updateLevels();
})();
