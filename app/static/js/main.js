document.addEventListener("DOMContentLoaded", () => {
    // Cursor-sensor dynamic background glow
    const dynamicBg = document.querySelector(".dynamic-bg");
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (dynamicBg && !prefersReduced) {
        let targetX = window.innerWidth * 0.5;
        let targetY = window.innerHeight * 0.35;
        let currentX = targetX;
        let currentY = targetY;
        let rafPending = false;

        const updateGlow = () => {
            currentX += (targetX - currentX) * 0.18;
            currentY += (targetY - currentY) * 0.18;

            const xRatio = Math.max(0, Math.min(1, currentX / Math.max(1, window.innerWidth)));
            const yRatio = Math.max(0, Math.min(1, currentY / Math.max(1, window.innerHeight)));
            // Cursor X/Y dynamically shifts complementary hues across violet -> cyan -> emerald -> rose
            const hue1 = Math.round(160 + xRatio * 140 + yRatio * 60) % 360;
            const hue2 = (hue1 + 65) % 360;
            const hue3 = (hue1 + 155) % 360;

            const root = document.documentElement;
            root.style.setProperty("--mx", `${currentX.toFixed(1)}px`);
            root.style.setProperty("--my", `${currentY.toFixed(1)}px`);
            root.style.setProperty("--hue1", String(hue1));
            root.style.setProperty("--hue2", String(hue2));
            root.style.setProperty("--hue3", String(hue3));

            if (Math.abs(targetX - currentX) > 0.5 || Math.abs(targetY - currentY) > 0.5) {
                requestAnimationFrame(updateGlow);
            } else {
                rafPending = false;
            }
        };

        window.addEventListener(
            "pointermove",
            (e) => {
                targetX = e.clientX;
                targetY = e.clientY;
                if (!rafPending) {
                    rafPending = true;
                    requestAnimationFrame(updateGlow);
                }
            },
            { passive: true }
        );
    }

    // Tactile click ripple for all buttons
    if (!prefersReduced) {
        document.addEventListener("click", (e) => {
            const btn = e.target.closest(".btn");
            if (!btn) return;
            const rect = btn.getBoundingClientRect();
            const size = Math.max(rect.width, rect.height);
            const ripple = document.createElement("span");
            ripple.className = "btn-ripple";
            ripple.style.width = `${size}px`;
            ripple.style.height = `${size}px`;
            ripple.style.left = `${e.clientX - rect.left - size / 2}px`;
            ripple.style.top = `${e.clientY - rect.top - size / 2}px`;
            btn.appendChild(ripple);
            ripple.addEventListener("animationend", () => ripple.remove());
        });
    }

    // Mobile navigation drawer
    const navToggle = document.getElementById("nav-toggle");
    const navLinks = document.getElementById("nav-links");
    if (navToggle && navLinks) {
        navToggle.addEventListener("click", () => {
            const expanded = navToggle.getAttribute("aria-expanded") === "true";
            navToggle.setAttribute("aria-expanded", String(!expanded));
            navLinks.classList.toggle("open");
        });
    }

    // Profile dropdown menu
    const profileTrigger = document.getElementById("profile-trigger");
    const profileDropdown = document.getElementById("profile-dropdown");
    if (profileTrigger && profileDropdown) {
        profileTrigger.addEventListener("click", (e) => {
            e.stopPropagation();
            const isOpen = profileDropdown.classList.toggle("open");
            profileTrigger.setAttribute("aria-expanded", String(isOpen));
        });

        document.addEventListener("click", (e) => {
            if (!profileDropdown.contains(e.target) && !profileTrigger.contains(e.target)) {
                profileDropdown.classList.remove("open");
                profileTrigger.setAttribute("aria-expanded", "false");
            }
        });

        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape") {
                profileDropdown.classList.remove("open");
                profileTrigger.setAttribute("aria-expanded", "false");
            }
        });
    }

    // Dismissible flash alerts
    document.querySelectorAll("[data-dismiss-alert]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const alert = btn.closest(".alert");
            if (alert) {
                alert.remove();
            }
        });
    });

    // Subtle form submit loading feedback
    document.querySelectorAll("form").forEach((form) => {
        form.addEventListener("submit", () => {
            const submitBtn = form.querySelector('button[type="submit"]');
            if (submitBtn && !submitBtn.dataset.noLoading) {
                submitBtn.setAttribute("aria-busy", "true");
            }
        });
    });

    // Interactive Google Maps-style Star Picker
    const starPicker = document.getElementById("star-picker");
    const ratingInput = document.getElementById("rating-value");
    const starMood = document.getElementById("star-mood");
    if (starPicker && ratingInput) {
        const moods = {
            1: "Needs improvement",
            2: "Fair session",
            3: "Good exchange",
            4: "Great mentor!",
            5: "Outstanding!"
        };
        const buttons = Array.from(starPicker.querySelectorAll(".star-btn"));
        let currentRating = parseInt(ratingInput.value || "5", 10);

        const renderStars = (activeVal, isHover = false) => {
            buttons.forEach((btn) => {
                const val = parseInt(btn.dataset.value, 10);
                btn.classList.toggle("active", !isHover && val <= activeVal);
                btn.classList.toggle("hovered", isHover && val <= activeVal);
                btn.setAttribute("aria-checked", String(val === currentRating));
            });
            if (starMood) {
                starMood.textContent = moods[activeVal] || "";
            }
        };

        renderStars(currentRating);

        buttons.forEach((btn) => {
            btn.addEventListener("mouseenter", () => {
                renderStars(parseInt(btn.dataset.value, 10), true);
            });
            btn.addEventListener("click", () => {
                currentRating = parseInt(btn.dataset.value, 10);
                ratingInput.value = String(currentRating);
                renderStars(currentRating, false);
            });
        });

        starPicker.addEventListener("mouseleave", () => {
            renderStars(currentRating, false);
        });
    }

    // Quick feedback highlight tags + character counter
    const commentBox = document.getElementById("comment");
    const charCount = document.getElementById("comment-char-count");
    if (commentBox) {
        const updateCount = () => {
            if (charCount) {
                charCount.textContent = `${commentBox.value.length} / 600`;
            }
        };
        updateCount();
        commentBox.addEventListener("input", updateCount);

        document.querySelectorAll(".quick-tag").forEach((tag) => {
            tag.addEventListener("click", () => {
                const phrase = tag.dataset.phrase;
                const isSelected = tag.classList.toggle("selected");
                let text = commentBox.value.trim();
                if (isSelected) {
                    if (!text.includes(phrase)) {
                        commentBox.value = text ? `${text} ${phrase}.` : `${phrase}.`;
                    }
                } else {
                    commentBox.value = text
                        .replace(`${phrase}.`, "")
                        .replace(phrase, "")
                        .replace(/\s{2,}/g, " ")
                        .trim();
                }
                updateCount();
            });
        });
    }

    // Quick campus meetup spot chips
    const locationInput = document.getElementById("meetup-location");
    if (locationInput) {
        document.querySelectorAll(".meetup-spot-chip").forEach((chip) => {
            chip.addEventListener("click", () => {
                locationInput.value = chip.dataset.spot;
                locationInput.focus();
            });
        });
    }

    // Live Session Chat (instant AJAX send + 4s polling)
    const chatThread = document.getElementById("chat-thread");
    const chatForm = document.getElementById("chat-form");
    if (chatThread && chatForm) {
        const pollUrl = chatThread.dataset.pollUrl;
        chatThread.scrollTop = chatThread.scrollHeight;

        const escapeHtml = (str) =>
            str
                .replace(/&/g, "&amp;")
                .replace(/</g, "&lt;")
                .replace(/>/g, "&gt;")
                .replace(/"/g, "&quot;");

        const renderMessages = (messages) => {
            if (!messages.length) {
                chatThread.innerHTML =
                    '<p class="muted small" style="margin:auto;">No messages yet. Say hello to agree on a meetup spot!</p>';
                return;
            }
            const wasAtBottom =
                chatThread.scrollHeight - chatThread.scrollTop - chatThread.clientHeight < 40;
            chatThread.innerHTML = messages
                .map(
                    (m) => `
                    <div class="chat-msg ${m.is_mine ? "mine" : ""}">
                        <div class="chat-meta">
                            <strong>${escapeHtml(m.sender_name)}</strong>
                            <span>${escapeHtml(m.created_at)}</span>
                        </div>
                        <div>${escapeHtml(m.body)}</div>
                    </div>`
                )
                .join("");
            if (wasAtBottom) {
                chatThread.scrollTop = chatThread.scrollHeight;
            }
        };

        const fetchMessages = async () => {
            try {
                const res = await fetch(pollUrl, { headers: { Accept: "application/json" } });
                if (res.ok) {
                    const data = await res.json();
                    renderMessages(data.messages || []);
                }
            } catch (_) {
                // Ignore transient polling errors
            }
        };

        chatForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const bodyField = chatForm.querySelector('textarea[name="body"]');
            const text = bodyField ? bodyField.value.trim() : "";
            if (!text) return;

            try {
                const formData = new FormData(chatForm);
                const res = await fetch(chatForm.action, {
                    method: "POST",
                    headers: { "X-Requested-With": "XMLHttpRequest" },
                    body: formData
                });
                if (res.ok) {
                    bodyField.value = "";
                    await fetchMessages();
                    chatThread.scrollTop = chatThread.scrollHeight;
                }
            } catch (_) {
                chatForm.submit();
            }
        });

        setInterval(fetchMessages, 4000);
    }
});
