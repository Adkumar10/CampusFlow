const themeToggle = document.getElementById("themeToggle");
const menuToggle = document.getElementById("menuToggle");
const sidebar = document.getElementById("sidebar");
const sidebarBackdrop = document.getElementById("sidebarBackdrop");
const dateElement = document.getElementById("todayDate");

// 1. Theme Persistence
if (localStorage.getItem("campusflow-theme") === "light") {
  document.body.classList.add("light");
}

themeToggle?.addEventListener("click", () => {
  document.body.classList.toggle("light");
  localStorage.setItem(
    "campusflow-theme",
    document.body.classList.contains("light") ? "light" : "dark"
  );
  updateDateTime();
});

// 2. Mobile Sidebar & Backdrop
function toggleSidebar(open) {
  if (!sidebar) return;
  const shouldOpen = typeof open === "boolean" ? open : !sidebar.classList.contains("open");
  sidebar.classList.toggle("open", shouldOpen);
  sidebarBackdrop?.classList.toggle("open", shouldOpen);
}

menuToggle?.addEventListener("click", () => toggleSidebar());
sidebarBackdrop?.addEventListener("click", () => toggleSidebar(false));
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") toggleSidebar(false);
});

// 3. Live HUD Date & Real-Time Clock
function updateDateTime() {
  if (!dateElement) return;
  const now = new Date();
  const dateStr = now.toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  const timeStr = now.toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  const clockColor = document.body.classList.contains("light") ? "#4f46e5" : "#38bdf8";
  dateElement.innerHTML = `${dateStr} · <strong style="color:${clockColor}">${timeStr}</strong>`;
}
updateDateTime();
setInterval(updateDateTime, 1000);

// 5. Cyber Text Scramble Effect on Greeting Title
function scrambleText(element, duration = 850) {
  if (!element) return;
  const finalText = element.textContent;
  const chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@#$%&*";
  const startTime = performance.now();

  function frame(now) {
    const progress = Math.min((now - startTime) / duration, 1);
    const revealedCount = Math.floor(progress * finalText.length);
    let output = "";

    for (let i = 0; i < finalText.length; i++) {
      const ch = finalText[i];
      output += ch === " " || i < revealedCount ? ch : chars[Math.floor(Math.random() * chars.length)];
    }
    element.textContent = output;
    if (progress < 1) requestAnimationFrame(frame);
    else element.textContent = finalText;
  }
  requestAnimationFrame(frame);
}

scrambleText(document.querySelector(".greeting h1"), 850);

// 6. Staggered 3D Entrance for Cards
document
  .querySelectorAll(".stat-card, .panel, .quick-card, .recommendation-card")
  .forEach((el, idx) => {
    el.classList.add("cf-reveal");
    el.style.animationDelay = `${Math.min(idx * 65, 500)}ms`;
  });

// 7. Animated Number Counters on Purely Numeric Stat Cards
document.querySelectorAll(".stat-card h2[data-count]").forEach((el) => {
  const raw = el.dataset.count.trim();
  const num = parseFloat(raw);
  if (isNaN(num)) return;

  const isFloat = raw.includes(".");
  const padZero = raw.startsWith("0") && raw.length === 2 && !isFloat;
  const duration = 900;
  const start = performance.now();

  function tick(now) {
    const t = Math.min((now - start) / duration, 1);
    const eased = 1 - Math.pow(1 - t, 3);
    const val = num * eased;

    if (isFloat) {
      el.textContent = val.toFixed(1);
    } else {
      const intVal = Math.round(val);
      el.textContent = padZero ? String(intVal).padStart(2, "0") : String(intVal);
    }

    if (t < 1) requestAnimationFrame(tick);
    else el.textContent = raw;
  }
  requestAnimationFrame(tick);
});

// 8. 3D Perspective Tilt + Cursor Spotlight
document
  .querySelectorAll(".stat-card, .quick-card, .recommendation-card")
  .forEach((card) => {
    card.addEventListener("mousemove", (e) => {
      const rect = card.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;

      card.style.setProperty("--mouse-x", `${x}px`);
      card.style.setProperty("--mouse-y", `${y}px`);

      const rotateY = (x / rect.width - 0.5) * 8;
      const rotateX = (0.5 - y / rect.height) * 8;
      card.style.transform = `perspective(900px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) translateY(-4px)`;
    });

    card.addEventListener("mouseleave", () => {
      card.style.transform = "";
    });
  });

// 9. Apply data-pct widths to all .progress-fill[data-pct]
document.querySelectorAll(".progress-fill[data-pct]").forEach((bar) => {
  const pct = Number(bar.dataset.pct || 0);
  bar.style.width = `${Math.max(0, Math.min(100, pct))}%`;
});

// 10. Interactive Neural Particle Constellation Background
(function initCyberCanvas() {
  const canvas = document.createElement("canvas");
  canvas.id = "cyber-canvas";
  document.body.prepend(canvas);

  const ctx = canvas.getContext("2d");
  let width = (canvas.width = window.innerWidth);
  let height = (canvas.height = window.innerHeight);

  const mouse = { x: null, y: null };
  window.addEventListener("mousemove", (e) => {
    mouse.x = e.clientX;
    mouse.y = e.clientY;
  });
  window.addEventListener("mouseleave", () => {
    mouse.x = null;
    mouse.y = null;
  });
  window.addEventListener("resize", () => {
    width = canvas.width = window.innerWidth;
    height = canvas.height = window.innerHeight;
  });

  const particleCount = Math.min(60, Math.floor((width * height) / 24000));
  const particles = Array.from({ length: particleCount }, () => ({
    x: Math.random() * width,
    y: Math.random() * height,
    vx: (Math.random() - 0.5) * 0.5,
    vy: (Math.random() - 0.5) * 0.5,
    r: Math.random() * 1.8 + 0.8,
  }));

  function animate() {
    ctx.clearRect(0, 0, width, height);
    const isLight = document.body.classList.contains("light");
    const nodeColor = isLight ? "rgba(79, 70, 229, 0.35)" : "rgba(139, 130, 255, 0.55)";

    for (let i = 0; i < particles.length; i++) {
      const p = particles[i];
      p.x += p.vx;
      p.y += p.vy;

      if (p.x < 0 || p.x > width) p.vx *= -1;
      if (p.y < 0 || p.y > height) p.vy *= -1;

      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fillStyle = nodeColor;
      ctx.fill();

      for (let j = i + 1; j < particles.length; j++) {
        const p2 = particles[j];
        const dist = Math.hypot(p.x - p2.x, p.y - p2.y);
        if (dist < 130) {
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(p2.x, p2.y);
          ctx.strokeStyle = `rgba(139, 130, 255, ${(1 - dist / 130) * 0.2})`;
          ctx.lineWidth = 0.8;
          ctx.stroke();
        }
      }

      if (mouse.x !== null) {
        const mDist = Math.hypot(p.x - mouse.x, p.y - mouse.y);
        if (mDist < 170) {
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(mouse.x, mouse.y);
          ctx.strokeStyle = `rgba(56, 189, 248, ${(1 - mDist / 170) * 0.42})`;
          ctx.lineWidth = 1;
          ctx.stroke();
        }
      }
    }
    requestAnimationFrame(animate);
  }
  animate();
})();

// 11. Top Scroll Progress Bar
(function initScrollHud() {
  const bar = document.createElement("div");
  bar.className = "scroll-hud-bar";
  document.body.prepend(bar);

  window.addEventListener(
    "scroll",
    () => {
      const scrollTop = window.scrollY || document.documentElement.scrollTop;
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      const pct = docHeight > 0 ? Math.min(100, (scrollTop / docHeight) * 100) : 0;
      bar.style.width = `${pct}%`;
    },
    { passive: true }
  );
})();

// 12. Click Shockwave Ring
document.addEventListener("click", (e) => {
  if (e.target.closest("button, a, input, select, textarea, label")) return;
  const wave = document.createElement("span");
  wave.className = "cyber-shockwave";
  wave.style.left = `${e.clientX}px`;
  wave.style.top = `${e.clientY}px`;
  document.body.appendChild(wave);
  wave.addEventListener("animationend", () => wave.remove(), { once: true });
});

// 13. Live Task Toggle + Completed Counter Sync
const tasksPanel = document.getElementById("tasksPanel");
const completedCountEl = document.getElementById("completedTasksCount");

document.querySelectorAll(".task-check-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const taskRow = btn.closest(".task");
    const taskId = taskRow?.dataset.taskId;
    const csrfToken = tasksPanel?.dataset.csrf;
    if (!taskId || !csrfToken) return;

    const res = await fetch(`/tasks/${taskId}/toggle`, {
      method: "POST",
      headers: { "X-CSRFToken": csrfToken },
    });

    if (res.ok) {
      const data = await res.json();
      const done = Boolean(data.is_completed);
      taskRow.classList.toggle("completed", done);
      btn.textContent = done ? "✓" : "";

      if (completedCountEl) {
        const current = parseInt(completedCountEl.textContent, 10) || 0;
        const next = Math.max(0, current + (done ? 1 : -1));
        completedCountEl.textContent = String(next).padStart(2, "0");
      }
    }
  });
});

// 14. Semester Goal Milestones Live Toggle
const goalPanel = document.getElementById("semesterGoalPanel");
if (goalPanel) {
  const csrf = goalPanel.dataset.csrf;
  const completedEl = document.getElementById("goalCompletedCount");
  const totalEl = document.getElementById("goalTotalCount");
  const pctEl = document.getElementById("goalPctLabel");
  const barEl = document.getElementById("goalProgressBar");
  const inlineSummaryEl = document.getElementById("goalInlineSummary");

  function refreshGoalBar() {
    const items = goalPanel.querySelectorAll(".goal-task-item");
    const done = goalPanel.querySelectorAll(".goal-task-item.completed").length;
    const total = items.length;
    const pct = total > 0 ? Math.round((done / total) * 100) : 0;
    if (completedEl) completedEl.textContent = String(done);
    if (totalEl) totalEl.textContent = String(total);
    if (pctEl) pctEl.textContent = `${pct}%`;
    if (barEl) barEl.style.width = `${pct}%`;
    if (inlineSummaryEl) inlineSummaryEl.textContent = `(${done} of ${total} checked)`;
  }

  goalPanel.querySelectorAll(".goal-check-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const row = btn.closest(".goal-task-item");
      const id = row?.dataset.goalTaskId;
      if (!id || !csrf) return;

      const res = await fetch(`/semester-goal/tasks/${id}/toggle`, {
        method: "POST",
        headers: { "X-CSRFToken": csrf },
      });

      if (res.ok) {
        const data = await res.json();
        const isDone = Boolean(data.is_completed);
        row.classList.toggle("completed", isDone);
        btn.textContent = isDone ? "✓" : "";
        refreshGoalBar();
      }
    });
  });
}

// 15. Auto-dismiss Toast Stack
document.querySelectorAll("#goalToastStack .goal-toast").forEach((toast) => {
  const removeToast = () => {
    toast.classList.add("hiding");
    toast.addEventListener("transitionend", () => toast.remove(), { once: true });
    setTimeout(() => toast.remove(), 450);
  };
  toast.querySelector(".goal-toast-close")?.addEventListener("click", removeToast);
  setTimeout(removeToast, 3500);
});

// 16. Focus / Pomodoro Timer on Productivity Page
const pomoBox = document.getElementById("pomodoroBox");
if (pomoBox) {
  const display = document.getElementById("pomodoroDisplay");
  const startBtn = document.getElementById("pomoStartBtn");
  const resetBtn = document.getElementById("pomoResetBtn");
  const saveBtn = document.getElementById("pomoSaveBtn");
  const subjectInput = document.getElementById("pomoSubjectInput");
  const csrf = pomoBox.dataset.csrf;

  let baseSeconds = 25 * 60;
  let remainingSeconds = baseSeconds;
  let intervalId = null;

  function renderTimer() {
    const mins = Math.floor(remainingSeconds / 60);
    const secs = remainingSeconds % 60;
    if (display) {
      display.textContent = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
    }
  }

  pomoBox.querySelectorAll("[data-pomo-mins]").forEach((btn) => {
    btn.addEventListener("click", () => {
      clearInterval(intervalId);
      intervalId = null;
      if (startBtn) startBtn.textContent = "Start Focus";
      baseSeconds = parseInt(btn.dataset.pomoMins || "25", 10) * 60;
      remainingSeconds = baseSeconds;
      renderTimer();
    });
  });

  startBtn?.addEventListener("click", () => {
    if (intervalId) {
      clearInterval(intervalId);
      intervalId = null;
      startBtn.textContent = "Resume Focus";
      return;
    }
    startBtn.textContent = "Pause";
    intervalId = setInterval(() => {
      if (remainingSeconds > 0) {
        remainingSeconds--;
        renderTimer();
      } else {
        clearInterval(intervalId);
        intervalId = null;
        startBtn.textContent = "Completed!";
      }
    }, 1000);
  });

  resetBtn?.addEventListener("click", () => {
    clearInterval(intervalId);
    intervalId = null;
    remainingSeconds = baseSeconds;
    if (startBtn) startBtn.textContent = "Start Focus";
    renderTimer();
  });

  saveBtn?.addEventListener("click", async () => {
    const elapsedMins = Math.max(1, Math.round((baseSeconds - remainingSeconds) / 60) || Math.round(baseSeconds / 60));
    const subject = subjectInput?.value.trim() || "General Focus";
    const res = await fetch("/study-sessions/add", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrf,
      },
      body: JSON.stringify({
        subject,
        duration_minutes: elapsedMins,
        notes: "Logged from Focus Timer",
      }),
    });
    if (res.ok) {
      window.location.reload();
    }
  });

  renderTimer();
}

// 17. Live Skill Slider AJAX Update
document.querySelectorAll(".skill-range-input").forEach((slider) => {
  const label = slider.closest(".item-card")?.querySelector(".skill-pct-label");
  const bar = slider.closest(".item-card")?.querySelector(".progress-fill");
  const csrf = slider.dataset.csrf;
  const skillId = slider.dataset.skillId;

  slider.addEventListener("input", () => {
    if (label) label.textContent = `${slider.value}%`;
    if (bar) bar.style.width = `${slider.value}%`;
  });

  slider.addEventListener("change", async () => {
    if (!csrf || !skillId) return;
    await fetch(`/skills/${skillId}/update`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrf,
      },
      body: JSON.stringify({ proficiency: Number(slider.value) }),
    });
  });
});
