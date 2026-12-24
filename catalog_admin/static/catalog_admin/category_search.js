/* Поиск по списку категорий в форме товара.
 *
 * Строка над списком оставляет подходящие категории. Выбор сам не меняется: текущая категория
 * всегда остаётся в списке. Без скрипта работает обычный список.
 */
(function () {
  const select = document.getElementById("id_category_id");
  if (!select) return;

  const options = Array.from(select.options);
  const search = document.createElement("input");
  search.type = "search";
  search.placeholder = "Найти категорию по названию";
  search.setAttribute("aria-label", "Найти категорию по названию");
  search.autocomplete = "off";
  search.className = "catalog-category-search";
  select.before(search);

  const plain = (text) => text.toLowerCase().replace(/ё/g, "е");

  function filter() {
    const words = plain(search.value).split(/\s+/).filter(Boolean);
    const chosen = select.selectedOptions[0];
    const shown = options.filter(
      (option) => option === chosen || words.every((word) => plain(option.text).includes(word))
    );
    select.replaceChildren(...shown);
    if (chosen) chosen.selected = true;
    if (words.length) select.size = Math.min(Math.max(shown.length, 2), 8);
    else select.removeAttribute("size");
  }

  search.addEventListener("input", filter);
  search.addEventListener("keydown", (event) => {
    if (event.key === "Enter") event.preventDefault();
  });
  select.addEventListener("change", () => {
    search.value = "";
    filter();
  });
})();
