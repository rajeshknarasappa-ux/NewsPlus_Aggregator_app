// Application state
const state = {
  view: "home", // "home" | "personalized" | "saved"
  category: "All",
  search: "",
  interests: [],
  currentArticle: null,
};

// DOM elements
const newsGrid = document.getElementById("newsGrid");
const emptyState = document.getElementById("emptyState");
const emptyTitle = document.getElementById("emptyTitle");
const emptyMessage = document.getElementById("emptyMessage");
const emptyActionBtn = document.getElementById("emptyActionBtn");

const viewTitle = document.getElementById("viewTitle");
const viewSubtitle = document.getElementById("viewSubtitle");
const savedCountEl = document.getElementById("savedCount");
const interestCountEl = document.getElementById("interestCount");

const searchInput = document.getElementById("searchInput");
const searchBtn = document.getElementById("searchBtn");
const clearSearchBtn = document.getElementById("clearSearchBtn");
const categoryBar = document.getElementById("categoryBar");

const navLinks = document.getElementById("navLinks");
const menuToggle = document.getElementById("menuToggle");

const interestsModal = document.getElementById("interestsModal");
const interestsForm = document.getElementById("interestsForm");
const openInterestsBtn = document.getElementById("openInterestsBtn");

const feedView = document.getElementById("feedView");
const articleDetailSection = document.getElementById("articleDetailSection");
const detailLoading = document.getElementById("detailLoading");
const detailContentWrap = document.getElementById("detailContentWrap");
const detailSaveBtn = document.getElementById("detailSaveBtn");
const detailNotice = document.getElementById("detailNotice");
const detailBody = document.getElementById("detailBody");
const backToNewsBtn = document.getElementById("backToNewsBtn");
const backToNewsBottomBtn = document.getElementById("backToNewsBottomBtn");

const articleModal = document.getElementById("articleModal");
const modalSaveBtn = document.getElementById("modalSaveBtn");
const modalOriginalLink = document.getElementById("modalOriginalLink");
const toastEl = document.getElementById("toast");

const refreshBtn = document.getElementById("refreshBtn");
const retryBtn = document.getElementById("retryBtn");
const loadingIndicator = document.getElementById("loadingIndicator");
const errorBanner = document.getElementById("errorBanner");
const errorText = document.getElementById("errorText");

let toastTimer = null;

function showToast(message) {
  toastEl.textContent = message;
  toastEl.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toastEl.classList.add("hidden");
  }, 2400);
}

// Fetch user interests and update UI
async function loadInterests() {
  const res = await fetch("/api/interests");
  const data = await res.json();
  state.interests = data.interests || [];
  interestCountEl.textContent = state.interests.length;

  // Sync modal checkboxes
  const checkboxes = interestsForm.querySelectorAll('input[name="category"]');
  checkboxes.forEach((cb) => {
    cb.checked = state.interests.includes(cb.value);
  });
}

// Refresh saved count badge
async function updateSavedCount() {
  const res = await fetch("/api/articles?saved=true");
  const data = await res.json();
  savedCountEl.textContent = (data.articles || []).length;
}

// Update header title/subtitle based on current view
function updateViewHeader() {
  if (state.view === "home") {
    viewTitle.textContent = "Top News Stories";
    viewSubtitle.textContent = "Browse the latest headlines across all categories.";
  } else if (state.view === "personalized") {
    viewTitle.textContent = "Your Personalized Feed";
    viewSubtitle.textContent =
      state.interests.length > 0
        ? `Showing news for: ${state.interests.join(", ")}`
        : "Choose your favourite categories to personalize this feed.";
  } else if (state.view === "saved") {
    viewTitle.textContent = "Saved News";
    viewSubtitle.textContent = "Articles you bookmarked to read anytime.";
  }
}

// Fetch and render articles for the current filters
async function loadArticles() {
  updateViewHeader();

  const params = new URLSearchParams();
  if (state.category && state.category !== "All") {
    params.set("category", state.category);
  }
  if (state.search.trim()) {
    params.set("search", state.search.trim());
  }
  if (state.view === "personalized") {
    params.set("personalized", "true");
  }
  if (state.view === "saved") {
    params.set("saved", "true");
  }

  try {
    const res = await fetch(`/api/articles?${params.toString()}`);
    if (!res.ok) throw new Error("Failed to load articles.");
    const data = await res.json();
    renderArticles(data.articles || [], data.needs_interests);
  } catch (err) {
    errorText.textContent = "Could not load articles from the server. Please try again.";
    errorBanner.classList.remove("hidden");
  }
}

function setLoading(isLoading) {
  loadingIndicator.classList.toggle("hidden", !isLoading);
  refreshBtn.disabled = isLoading;
  refreshBtn.textContent = isLoading ? "Refreshing..." : "\u21bb Refresh News";
}

async function refreshNews(showSuccessToast = false) {
  setLoading(true);
  errorBanner.classList.add("hidden");

  try {
    const res = await fetch("/api/refresh", { method: "POST" });
    const data = await res.json();
    if (!res.ok || data.status === "error") {
      throw new Error(data.error || "Unable to fetch latest news.");
    }
    if (showSuccessToast) {
      const msg = data.inserted > 0
        ? `Added ${data.inserted} new articles!`
        : "News is up to date!";
      showToast(msg);
    }
  } catch (err) {
    errorText.textContent = err.message || "Showing cached articles if available.";
    errorBanner.classList.remove("hidden");
  } finally {
    setLoading(false);
    await loadArticles();
  }
}

function renderArticles(articles, needsInterests) {
  newsGrid.innerHTML = "";

  if (articles.length === 0) {
    emptyState.classList.remove("hidden");
    emptyActionBtn.classList.add("hidden");

    if (needsInterests) {
      emptyTitle.textContent = "No interests selected yet";
      emptyMessage.textContent = "Pick your favourite news categories to see your personalized feed.";
      emptyActionBtn.classList.remove("hidden");
    } else if (state.view === "saved") {
      emptyTitle.textContent = "No saved articles yet";
      emptyMessage.textContent = "Click 'Save' on any news card to bookmark it here.";
    } else {
      emptyTitle.textContent = "No matching articles";
      emptyMessage.textContent = "Try clearing your search or choosing a different category.";
    }
    return;
  }

  emptyState.classList.add("hidden");

  articles.forEach((article) => {
    const card = document.createElement("article");
    card.className = "news-card";

    const imageUrl = getArticleImageUrl(article);
    card.innerHTML = `
      <img class="card-image" src="${escapeHtml(imageUrl)}" alt="${escapeHtml(article.title)}" loading="lazy" />
      <div class="card-body">
        <div class="card-top">
          <span class="card-category">${escapeHtml(article.category)}</span>
          <span class="card-date">${escapeHtml(article.published_at)}</span>
        </div>
        <div class="card-source">${escapeHtml(article.source)}</div>
        <h2 class="card-title">${escapeHtml(article.title)}</h2>
        <p class="card-desc">${escapeHtml(article.description)}</p>
        <div class="card-footer">
          <button class="btn-link read-more-btn" data-id="${article.id}">Read More &rarr;</button>
          <button class="save-btn ${article.is_saved ? "saved" : ""}" data-id="${article.id}" data-saved="${article.is_saved}">
            ${article.is_saved ? "Saved" : "Save"}
          </button>
        </div>
      </div>
    `;

    applyImageFallback(card.querySelector(".card-image"));
    card.querySelector(".card-image").addEventListener("click", () => openArticleModal(article.id));
    card.querySelector(".card-title").addEventListener("click", () => openArticleModal(article.id));
    card.querySelector(".read-more-btn").addEventListener("click", () => openArticleModal(article.id));
    card.querySelector(".save-btn").addEventListener("click", (e) => {
      const btn = e.currentTarget;
      const isSaved = btn.dataset.saved === "true";
      toggleSaveArticle(article.id, isSaved);
    });

    newsGrid.appendChild(card);
  });
}

const DEFAULT_FALLBACK_IMAGE = "/static/images/fallback.jpg";

function getArticleImageUrl(article) {
  if (!article || !article.image_url) {
    return DEFAULT_FALLBACK_IMAGE;
  }
  return article.image_url.replace(/\.svg$/i, ".jpg");
}

function applyImageFallback(imgEl) {
  imgEl.addEventListener("error", () => {
    if (imgEl.dataset.fallbackApplied === "true") return;
    imgEl.dataset.fallbackApplied = "true";
    imgEl.src = DEFAULT_FALLBACK_IMAGE;
  });
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

async function toggleSaveArticle(articleId, currentlySaved) {
  const method = currentlySaved ? "DELETE" : "POST";
  const res = await fetch(`/api/saved/${articleId}`, { method });
  if (res.ok) {
    showToast(currentlySaved ? "Removed from Saved News" : "Article saved!");
    await updateSavedCount();
    await loadArticles();

    if (state.currentArticle && state.currentArticle.id === articleId) {
      state.currentArticle.is_saved = !currentlySaved;
      updateModalSaveButton();
    }
  }
}

async function openArticleModal(articleId) {
  feedView.classList.add("hidden");
  articleDetailSection.classList.remove("hidden");
  detailLoading.classList.remove("hidden");
  detailContentWrap.classList.add("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });

  try {
    const res = await fetch(`/api/articles/${articleId}`);
    if (!res.ok) throw new Error("Failed to load article.");
    const article = await res.json();
    state.currentArticle = article;

    document.getElementById("detailCategory").textContent = article.category;
    document.getElementById("detailSource").textContent = article.source;
    document.getElementById("detailDate").textContent = article.published_at;
    document.getElementById("detailTitle").textContent = article.title;

    const detailImg = document.getElementById("detailImage");
    detailImg.dataset.fallbackApplied = "false";
    detailImg.src = getArticleImageUrl(article);
    detailImg.alt = article.title;

    const text = (article.content || article.description || "").trim();
    const paragraphs = text ? text.split(/\n\s*\n/) : [];
    detailBody.innerHTML = "";
    if (paragraphs.length > 0) {
      paragraphs.forEach((p) => {
        const pEl = document.createElement("p");
        pEl.textContent = p.trim();
        detailBody.appendChild(pEl);
      });
    } else {
      const pEl = document.createElement("p");
      pEl.textContent = article.description || "No content available for this article.";
      detailBody.appendChild(pEl);
    }

    detailNotice.classList.toggle("hidden", Boolean(article.full_content_available));
    updateModalSaveButton();
    detailContentWrap.classList.remove("hidden");
  } catch (err) {
    closeArticleDetail();
    showToast("Could not load article details.");
  } finally {
    detailLoading.classList.add("hidden");
  }
}

function closeArticleDetail() {
  articleDetailSection.classList.add("hidden");
  feedView.classList.remove("hidden");
}

function updateModalSaveButton() {
  if (!state.currentArticle) return;
  const isSaved = state.currentArticle.is_saved;
  detailSaveBtn.textContent = isSaved ? "Saved" : "Save Article";
  detailSaveBtn.classList.toggle("saved", isSaved);
  if (modalSaveBtn) {
    modalSaveBtn.textContent = isSaved ? "Saved (Remove)" : "Save Article";
  }
}

// Event Listeners
document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    closeArticleDetail();
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.view = btn.dataset.view;
    navLinks.classList.remove("open");
    loadArticles();
  });
});

backToNewsBtn.addEventListener("click", closeArticleDetail);
backToNewsBottomBtn.addEventListener("click", closeArticleDetail);
detailSaveBtn.addEventListener("click", () => {
  if (!state.currentArticle) return;
  toggleSaveArticle(state.currentArticle.id, state.currentArticle.is_saved);
});

document.getElementById("brandLink").addEventListener("click", (e) => {
  e.preventDefault();
  document.querySelector('.nav-btn[data-view="home"]').click();
});

categoryBar.addEventListener("click", (e) => {
  const pill = e.target.closest(".cat-pill");
  if (!pill) return;
  categoryBar.querySelectorAll(".cat-pill").forEach((p) => p.classList.remove("active"));
  pill.classList.add("active");
  state.category = pill.dataset.category;
  loadArticles();
});

function triggerSearch() {
  state.search = searchInput.value;
  clearSearchBtn.classList.toggle("hidden", state.search.trim() === "");
  loadArticles();
}

searchBtn.addEventListener("click", triggerSearch);
searchInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") triggerSearch();
});
searchInput.addEventListener("input", () => {
  clearSearchBtn.classList.toggle("hidden", searchInput.value.trim() === "");
});
clearSearchBtn.addEventListener("click", () => {
  searchInput.value = "";
  triggerSearch();
});

openInterestsBtn.addEventListener("click", () => {
  navLinks.classList.remove("open");
  interestsModal.classList.remove("hidden");
});
emptyActionBtn.addEventListener("click", () => {
  interestsModal.classList.remove("hidden");
});

interestsForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const selected = Array.from(
    interestsForm.querySelectorAll('input[name="category"]:checked')
  ).map((cb) => cb.value);

  const res = await fetch("/api/interests", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ categories: selected }),
  });

  if (res.ok) {
    interestsModal.classList.add("hidden");
    await loadInterests();
    showToast("Interests saved!");
    if (state.view === "personalized") {
      loadArticles();
    }
  }
});

modalSaveBtn.addEventListener("click", () => {
  if (!state.currentArticle) return;
  toggleSaveArticle(state.currentArticle.id, state.currentArticle.is_saved);
});

document.querySelectorAll("[data-close]").forEach((el) => {
  el.addEventListener("click", () => {
    const targetId = el.dataset.close;
    document.getElementById(targetId).classList.add("hidden");
  });
});

menuToggle.addEventListener("click", () => {
  const isOpen = navLinks.classList.toggle("open");
  menuToggle.setAttribute("aria-expanded", String(isOpen));
});

refreshBtn.addEventListener("click", () => refreshNews(true));
retryBtn.addEventListener("click", () => refreshNews(true));

// Initialize app on page load
async function init() {
  applyImageFallback(document.getElementById("modalImage"));
  applyImageFallback(document.getElementById("detailImage"));
  await loadInterests();
  await updateSavedCount();
  await refreshNews(false);
}

init();
