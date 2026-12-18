(function () {
  const searchForm = document.getElementById("course-picker-search-form");
  const searchInput = document.getElementById("course-picker-search");
  const courseSelect = document.getElementById("course-picker-course");
  const levelSelect = document.getElementById("course-picker-level");

  if (!searchForm || !searchInput || !courseSelect || !levelSelect) {
    return;
  }

  const courseOptions = Array.from(courseSelect.options).slice(1);
  const levelOptions = Array.from(levelSelect.options).slice(1);
  let appliedQuery = "";

  function normalize(value) {
    return value.trim().toLocaleLowerCase();
  }

  function filterCourses() {
    const query = appliedQuery;
    courseOptions.forEach(function (option) {
      const courseMatches = normalize(option.textContent).includes(query);
      const levelMatches = levelOptions.some(function (levelOption) {
        return (
          levelOption.dataset.courseId === option.value &&
          normalize(levelOption.textContent).includes(query)
        );
      });
      option.hidden = Boolean(query) && !courseMatches && !levelMatches;
    });

    const selectedCourse = courseOptions.find(function (option) {
      return option.value === courseSelect.value;
    });
    if (selectedCourse && selectedCourse.hidden) {
      courseSelect.value = "";
    }
    updateLevels();
  }

  function updateLevels() {
    const courseId = courseSelect.value;
    const query = appliedQuery;
    const selectedCourse = courseOptions.find(function (option) {
      return option.value === courseId;
    });
    const courseMatches = selectedCourse && normalize(selectedCourse.textContent).includes(query);

    levelOptions.forEach(function (option) {
      const belongsToCourse = option.dataset.courseId === courseId;
      const levelMatches = normalize(option.textContent).includes(query);
      option.hidden =
        !courseId ||
        !belongsToCourse ||
        (Boolean(query) && !courseMatches && !levelMatches);
    });
    levelSelect.value = "";
    levelSelect.disabled = !courseId;
  }

  searchForm.addEventListener("submit", function (event) {
    event.preventDefault();
    appliedQuery = normalize(searchInput.value);
    filterCourses();
  });
  courseSelect.addEventListener("change", updateLevels);
  updateLevels();
})();
