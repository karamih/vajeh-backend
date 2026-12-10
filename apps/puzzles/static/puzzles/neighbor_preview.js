(function () {
  "use strict";

  var root = document.getElementById("neighbor-preview");
  var input = document.getElementById("id_word_text");
  if (!root || !input) {
    return;
  }
  var button = root.querySelector("button");
  var output = root.querySelector(".neighbor-preview-output");

  function showMessage(text, isError) {
    output.textContent = "";
    var paragraph = document.createElement("p");
    paragraph.textContent = text;
    if (isError) {
      paragraph.style.color = "var(--error-fg, #ba2121)";
    }
    output.appendChild(paragraph);
  }

  function render(data) {
    if (data.error) {
      showMessage(data.error, true);
      return;
    }
    output.textContent = "";
    var heading = document.createElement("p");
    heading.textContent =
      "Closest " + data.neighbors.length + ' words to "' + data.word + '" (rank, word, similarity):';
    output.appendChild(heading);
    var table = document.createElement("table");
    data.neighbors.forEach(function (item) {
      var row = table.insertRow();
      row.insertCell().textContent = "#" + item.rank;
      row.insertCell().textContent = item.word;
      row.insertCell().textContent = item.similarity.toFixed(3);
    });
    output.appendChild(table);
  }

  button.addEventListener("click", function () {
    var word = input.value.trim();
    if (!word) {
      showMessage("Type a word first.", true);
      return;
    }
    button.disabled = true;
    showMessage("Loading...", false);
    fetch(root.dataset.url + "?word=" + encodeURIComponent(word), {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    })
      .then(function (response) {
        return response.json();
      })
      .then(render)
      .catch(function () {
        showMessage("Could not load the preview.", true);
      })
      .finally(function () {
        button.disabled = false;
      });
  });
})();