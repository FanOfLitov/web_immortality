// TimeCapsule Messenger - Frontend Application

const API_BASE = '/api';
let currentUser = null;
let authToken = localStorage.getItem('token');

// API Helper
async function api(endpoint, options = {}) {
    const headers = {
        'Content-Type': 'application/json',
        ...options.headers
    };
    
    if (authToken) {
        headers['Authorization'] = `Bearer ${authToken}`;
    }
    
    const response = await fetch(`${API_BASE}${endpoint}`, {
        ...options,
        headers
    });
    
    if (response.status === 401) {
        logout();
        throw new Error('Unauthorized');
    }
    
    if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.detail || 'Request failed');
    }
    
    return response.json();
}

// Toast notifications
function showToast(message, type = 'info') {
    let container = document.querySelector('.toast-container');
    if (!container) {
        container = document.createElement('div');
        container.className = 'toast-container';
        document.body.appendChild(container);
    }
    
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    
    setTimeout(() => {
        toast.style.animation = 'toast-in 300ms ease-out reverse';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

// Auth functions
async function register(username, email, password) {
    const data = await api('/auth/register', {
        method: 'POST',
        body: JSON.stringify({ username, email, password })
    });
    authToken = data.access_token;
    localStorage.setItem('token', authToken);
    await loadUser();
    return data;
}

async function login(username, password) {
    const formData = new FormData();
    formData.append('username', username);
    formData.append('password', password);
    
    const response = await fetch(`${API_BASE}/auth/login`, {
        method: 'POST',
        body: formData
    });
    
    if (!response.ok) {
        throw new Error('Invalid credentials');
    }
    
    const data = await response.json();
    authToken = data.access_token;
    localStorage.setItem('token', authToken);
    await loadUser();
    return data;
}

function logout() {
    authToken = null;
    currentUser = null;
    localStorage.removeItem('token');
    window.location.hash = '#/login';
    renderApp();
}

async function loadUser() {
    if (!authToken) return null;
    try {
        currentUser = await api('/users/me');
        return currentUser;
    } catch (e) {
        logout();
        return null;
    }
}

// Date formatting
function formatDate(dateStr) {
    const date = new Date(dateStr);
    const now = new Date();
    const diff = now - date;
    
    if (diff < 60000) return 'Just now';
    if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
    if (diff < 604800000) return `${Math.floor(diff / 86400000)}d ago`;
    
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

function formatCountdown(targetDate) {
    const target = new Date(targetDate);
    const now = new Date();
    const diff = target - now;
    
    if (diff <= 0) return 'Unlocked';
    
    const days = Math.floor(diff / 86400000);
    const hours = Math.floor((diff % 86400000) / 3600000);
    const minutes = Math.floor((diff % 3600000) / 60000);
    
    if (days > 0) return `${days}d ${hours}h`;
    if (hours > 0) return `${hours}h ${minutes}m`;
    return `${minutes}m`;
}

// Get initials
function getInitials(name) {
    if (!name) return '?';
    return name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2);
}

// Render functions
function renderHeader() {
    return `
        <header class="header">
            <a href="#/" class="header-logo">
                <div class="header-logo-icon">TC</div>
                <span>TimeCapsule</span>
            </a>
            <div class="header-search">
                <input type="text" class="search-input" placeholder="Search capsules, polls, users..." id="search-input">
            </div>
            <div class="header-actions">
                ${currentUser ? `
                    <button class="header-icon-btn" onclick="openModal('create-capsule')" title="Create Capsule">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <circle cx="12" cy="12" r="10"/>
                            <polyline points="12,6 12,12 16,14"/>
                        </svg>
                    </button>
                    <button class="header-icon-btn" onclick="openModal('create-poll')" title="Create Poll">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M18 20V10M12 20V4M6 20v-6"/>
                        </svg>
                    </button>
                    <div class="user-avatar" onclick="toggleUserMenu()" title="${currentUser.display_name || currentUser.username}">
                        ${currentUser.avatar_url ? 
                            `<img src="${currentUser.avatar_url}" alt="">` : 
                            getInitials(currentUser.display_name || currentUser.username)}
                    </div>
                ` : `
                    <a href="#/login" class="btn btn-primary btn-sm">Sign In</a>
                `}
            </div>
        </header>
    `;
}

function renderNav() {
    if (!currentUser) return '';
    
    return `
        <nav class="nav-sidebar">
            <a href="#/" class="nav-item ${window.location.hash === '#/' || window.location.hash === '' ? 'active' : ''}">
                <span class="nav-item-icon">🏠</span>
                <span>Home</span>
            </a>
            <a href="#/capsules" class="nav-item ${window.location.hash === '#/capsules' ? 'active' : ''}">
                <span class="nav-item-icon">⏰</span>
                <span>My Capsules</span>
            </a>
            <a href="#/polls" class="nav-item ${window.location.hash === '#/polls' ? 'active' : ''}">
                <span class="nav-item-icon">📊</span>
                <span>Predictions</span>
            </a>
            <a href="#/messages" class="nav-item ${window.location.hash === '#/messages' ? 'active' : ''}">
                <span class="nav-item-icon">💬</span>
                <span>Messages</span>
            </a>
            <a href="#/wall/${currentUser.username}" class="nav-item ${window.location.hash.includes('/wall/') ? 'active' : ''}">
                <span class="nav-item-icon">📝</span>
                <span>My Wall</span>
            </a>
            <a href="#/profile" class="nav-item ${window.location.hash === '#/profile' ? 'active' : ''}">
                <span class="nav-item-icon">👤</span>
                <span>Profile</span>
            </a>
        </nav>
    `;
}

function renderCapsuleCard(capsule) {
    const isLocked = !capsule.unlocked;
    const countdown = formatCountdown(capsule.unlock_at);
    
    return `
        <div class="card capsule-card ${isLocked ? 'locked' : ''}">
            ${isLocked ? `
                <div class="capsule-badge frozen">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <rect x="3" y="11" width="18" height="11" rx="2" ry="2"/>
                        <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
                    </svg>
                    Frozen
                </div>
            ` : `
                <div class="capsule-badge from-past">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <circle cx="12" cy="12" r="10"/>
                        <polyline points="12,6 12,12 16,14"/>
                    </svg>
                    From the past
                </div>
            `}
            <div class="capsule-content">${capsule.content}</div>
            <div class="post-author">
                <div class="post-author-avatar">${getInitials(capsule.author_display_name || capsule.author_username)}</div>
                <div class="post-author-info">
                    <div class="post-author-name">${capsule.author_display_name || capsule.author_username}</div>
                    <div class="post-author-time">${formatDate(capsule.created_at)}</div>
                </div>
            </div>
            ${isLocked ? `
                <div class="capsule-countdown">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <circle cx="12" cy="12" r="10"/>
                        <polyline points="12,6 12,12 16,14"/>
                    </svg>
                    Unlocks in ${countdown}
                </div>
            ` : `
                <div class="text-muted" style="font-size: 12px; margin-top: 8px;">
                    Locked until ${new Date(capsule.unlock_at).toLocaleString()}
                </div>
            `}
        </div>
    `;
}

function renderPollCard(poll) {
    return `
        <div class="card poll-card" data-poll-id="${poll.id}">
            <div class="poll-question">${poll.question}</div>
            <div class="poll-options">
                ${poll.options.map((option, i) => `
                    <div class="poll-option ${poll.user_vote === i ? 'selected' : ''}" 
                         onclick="votePoll('${poll.id}', ${i})"
                         ${poll.user_vote !== null || poll.is_closed ? 'style="cursor: default;"' : ''}>
                        <div class="poll-option-bar" style="width: ${poll.results ? (poll.results[i] / Math.max(...poll.results, 1) * 100) : 0}%"></div>
                        <div class="poll-option-content">
                            <span>${option}</span>
                            ${poll.results ? `<span class="poll-votes">${poll.results[i]} votes</span>` : ''}
                        </div>
                    </div>
                `).join('')}
            </div>
            <div class="poll-timer">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <circle cx="12" cy="12" r="10"/>
                    <polyline points="12,6 12,12 16,14"/>
                </svg>
                ${poll.is_closed ? 'Closed' : `Closes ${formatDate(poll.closes_at)}`} • ${poll.total_votes} predictions
            </div>
            <div style="margin-top: 12px; font-size: 13px; color: var(--text-secondary);">
                by ${poll.author_display_name || poll.author_username}
            </div>
        </div>
    `;
}

function renderPostCard(post) {
    return `
        <div class="card post-card">
            <div class="post-author">
                <div class="post-author-avatar">${getInitials(post.author.display_name || post.author.username)}</div>
                <div class="post-author-info">
                    <div class="post-author-name">${post.author.is_anonymous ? 'Anonymous' : (post.author.display_name || post.author.username)}</div>
                    <div class="post-author-time">${formatDate(post.created_at)}</div>
                </div>
            </div>
            <div class="post-content">${post.content}</div>
            <div class="post-actions">
                <button class="post-action" onclick="likePost('${post.id}')">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>
                    </svg>
                    Like
                </button>
                <button class="post-action" onclick="showComments('${post.id}')">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
                    </svg>
                    Comment
                </button>
                <button class="post-action">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <circle cx="18" cy="5" r="3"/>
                        <circle cx="6" cy="12" r="3"/>
                        <circle cx="18" cy="19" r="3"/>
                        <line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/>
                        <line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/>
                    </svg>
                    Share
                </button>
            </div>
        </div>
    `;
}

async function renderFeed() {
    const feed = document.getElementById('feed');
    if (!feed) return;
    
    try {
        const data = await api('/feed');
        const items = data.items || [];
        
        if (items.length === 0) {
            feed.innerHTML = `
                <div class="empty-state">
                    <div class="empty-state-icon">⏰</div>
                    <div class="empty-state-title">No content yet</div>
                    <div class="empty-state-text">Create your first capsule or prediction poll!</div>
                    <button class="btn btn-primary" onclick="openModal('create-capsule')">Create Capsule</button>
                </div>
            `;
            return;
        }
        
        feed.innerHTML = items.map(item => {
            if (item.type === 'capsule') {
                return renderCapsuleCard({
                    ...item,
                    content: item.content,
                    author_username: item.author?.username,
                    author_display_name: item.author?.display_name,
                    unlocked_at: item.unlocked_at || item.created_at,
                    unlock_at: item.unlock_at || item.created_at
                });
            } else if (item.type === 'poll') {
                return renderPollCard(item);
            } else if (item.type === 'post') {
                return renderPostCard(item);
            }
            return '';
        }).join('');
        
    } catch (e) {
        feed.innerHTML = `<div class="text-danger">Failed to load feed</div>`;
    }
}

function renderSidebar() {
    return `
        <aside class="feed-sidebar">
            <div class="sidebar-section">
                <div class="sidebar-title">Recommended for you</div>
                <div id="recommended-users">
                    <div class="text-muted text-center">Loading...</div>
                </div>
            </div>
            <div class="sidebar-section">
                <div class="sidebar-title">Active Predictions</div>
                <div id="active-polls">
                    <div class="text-muted text-center">Loading...</div>
                </div>
            </div>
        </aside>
    `;
}

// Modal functions
function openModal(type) {
    const modal = document.getElementById('modal');
    const modalBody = document.getElementById('modal-body');
    
    if (type === 'create-capsule') {
        modalBody.innerHTML = `
            <h3 style="margin-bottom: 24px;">Create Time Capsule</h3>
            <div class="form-group">
                <label class="form-label">Message</label>
                <textarea class="form-input" id="capsule-content" rows="4" placeholder="Write a message to your future self..."></textarea>
            </div>
            <div class="form-group">
                <label class="form-label">Unlock Date & Time</label>
                <input type="datetime-local" class="form-input" id="capsule-date">
            </div>
            <div class="form-group">
                <label class="form-label">Send to (optional)</label>
                <input type="text" class="form-input" id="capsule-target" placeholder="Username">
            </div>
            <div class="modal-footer" style="padding: 0; border: none; margin-top: 24px;">
                <button class="btn btn-primary" onclick="createCapsule()">Create Capsule</button>
            </div>
        `;
        
        // Set minimum date to now
        const dateInput = document.getElementById('capsule-date');
        const now = new Date();
        now.setMinutes(now.getMinutes() + 1);
        dateInput.min = now.toISOString().slice(0, 16);
    }
    
    if (type === 'create-poll') {
        modalBody.innerHTML = `
            <h3 style="margin-bottom: 24px;">Create Prediction Poll</h3>
            <div class="form-group">
                <label class="form-label">Question</label>
                <input type="text" class="form-input" id="poll-question" placeholder="What will happen?">
            </div>
            <div class="form-group">
                <label class="form-label">Options (one per line)</label>
                <textarea class="form-input" id="poll-options" rows="4" placeholder="Option 1&#10;Option 2"></textarea>
            </div>
            <div class="form-group">
                <label class="form-label">Category</label>
                <select class="form-input" id="poll-category">
                    <option value="">Select category</option>
                    <option value="sports">Sports</option>
                    <option value="politics">Politics</option>
                    <option value="tech">Technology</option>
                    <option value="entertainment">Entertainment</option>
                    <option value="other">Other</option>
                </select>
            </div>
            <div class="form-group">
                <label class="form-label">Closes At</label>
                <input type="datetime-local" class="form-input" id="poll-date">
            </div>
            <div class="modal-footer" style="padding: 0; border: none; margin-top: 24px;">
                <button class="btn btn-primary" onclick="createPoll()">Create Poll</button>
            </div>
        `;
        
        const dateInput = document.getElementById('poll-date');
        const now = new Date();
        now.setHours(now.getHours() + 1);
        dateInput.min = now.toISOString().slice(0, 16);
    }
    
    modal.classList.add('active');
}

function closeModal() {
    const modal = document.getElementById('modal');
    modal.classList.remove('active');
}

// Action functions
async function createCapsule() {
    const content = document.getElementById('capsule-content').value;
    const unlockAt = document.getElementById('capsule-date').value;
    const targetUsername = document.getElementById('capsule-target').value;
    
    if (!content || !unlockAt) {
        showToast('Please fill in all required fields', 'error');
        return;
    }
    
    try {
        await api('/capsules', {
            method: 'POST',
            body: JSON.stringify({
                content,
                unlock_at: new Date(unlockAt).toISOString(),
                capsule_type: targetUsername ? 'message' : 'message'
            })
        });
        
        showToast('Capsule created! It will unlock at the specified time.', 'success');
        closeModal();
        renderApp();
    } catch (e) {
        showToast('Failed to create capsule: ' + e.message, 'error');
    }
}

async function createPoll() {
    const question = document.getElementById('poll-question').value;
    const optionsText = document.getElementById('poll-options').value;
    const category = document.getElementById('poll-category').value;
    const closesAt = document.getElementById('poll-date').value;
    
    if (!question || !optionsText || !closesAt) {
        showToast('Please fill in all required fields', 'error');
        return;
    }
    
    const options = optionsText.split('\n').filter(o => o.trim());
    if (options.length < 2) {
        showToast('Please provide at least 2 options', 'error');
        return;
    }
    
    try {
        await api('/polls', {
            method: 'POST',
            body: JSON.stringify({
                question,
                options,
                category: category || undefined,
                closes_at: new Date(closesAt).toISOString()
            })
        });
        
        showToast('Prediction poll created!', 'success');
        closeModal();
        renderApp();
    } catch (e) {
        showToast('Failed to create poll: ' + e.message, 'error');
    }
}

async function votePoll(pollId, optionIndex) {
    try {
        await api(`/polls/${pollId}/vote`, {
            method: 'POST',
            body: JSON.stringify({ option_index: optionIndex })
        });
        showToast('Vote recorded!', 'success');
        renderApp();
    } catch (e) {
        showToast('Failed to vote: ' + e.message, 'error');
    }
}

async function likePost(postId) {
    try {
        await api(`/posts/${postId}/react?reaction_type=like`, { method: 'POST' });
        showToast('Liked!', 'success');
    } catch (e) {
        showToast('Failed to like: ' + e.message, 'error');
    }
}

async function showComments(postId) {
    showToast('Comments coming soon!', 'info');
}

// Page renderers
function renderLoginPage() {
    return `
        <div class="auth-container">
            <div class="auth-card">
                <div class="auth-logo">
                    <div class="auth-logo-icon">TC</div>
                </div>
                <h1 class="auth-title">Welcome back</h1>
                <p class="auth-subtitle">Sign in to access your time capsules</p>
                <form onsubmit="handleLogin(event)">
                    <div class="form-group">
                        <label class="form-label">Username</label>
                        <input type="text" class="form-input" id="login-username" required>
                    </div>
                    <div class="form-group">
                        <label class="form-label">Password</label>
                        <input type="password" class="form-input" id="login-password" required>
                    </div>
                    <button type="submit" class="btn btn-primary" style="width: 100%;">Sign In</button>
                </form>
                <div class="auth-footer">
                    Don't have an account? <a href="#/register">Sign up</a>
                </div>
            </div>
        </div>
    `;
}

function renderRegisterPage() {
    return `
        <div class="auth-container">
            <div class="auth-card">
                <div class="auth-logo">
                    <div class="auth-logo-icon">TC</div>
                </div>
                <h1 class="auth-title">Create account</h1>
                <p class="auth-subtitle">Start sending messages to the future</p>
                <form onsubmit="handleRegister(event)">
                    <div class="form-group">
                        <label class="form-label">Username</label>
                        <input type="text" class="form-input" id="register-username" required pattern="[a-zA-Z0-9_]+" minlength="3">
                    </div>
                    <div class="form-group">
                        <label class="form-label">Email</label>
                        <input type="email" class="form-input" id="register-email" required>
                    </div>
                    <div class="form-group">
                        <label class="form-label">Password</label>
                        <input type="password" class="form-input" id="register-password" required minlength="8">
                    </div>
                    <button type="submit" class="btn btn-primary" style="width: 100%;">Create Account</button>
                </form>
                <div class="auth-footer">
                    Already have an account? <a href="#/login">Sign in</a>
                </div>
            </div>
        </div>
    `;
}

function renderProfilePage() {
    if (!currentUser) return renderLoginPage();
    
    return `
        <div class="main-content" style="margin-left: 0; max-width: 800px; margin: 64px auto;">
            <div class="profile-header">
                <div class="profile-avatar">${getInitials(currentUser.display_name || currentUser.username)}</div>
                <div class="profile-info">
                    <div class="profile-name">${currentUser.display_name || currentUser.username}</div>
                    <div class="profile-username">@${currentUser.username}</div>
                    <div class="profile-bio">${currentUser.bio || 'No bio yet'}</div>
                    <div class="profile-stats">
                        <div class="profile-stat">
                            <div class="profile-stat-value">${currentUser.reputation || 0}</div>
                            <div class="profile-stat-label">Reputation</div>
                        </div>
                        <div class="profile-stat">
                            <div class="profile-stat-value">${currentUser.followers_count || 0}</div>
                            <div class="profile-stat-label">Followers</div>
                        </div>
                        <div class="profile-stat">
                            <div class="profile-stat-value">${currentUser.following_count || 0}</div>
                            <div class="profile-stat-label">Following</div>
                        </div>
                    </div>
                </div>
            </div>
            <div class="card">
                <h3 style="margin-bottom: 16px;">Privacy Settings</h3>
                <div class="form-group">
                    <label class="form-label">Profile Visibility</label>
                    <select class="form-input" id="privacy-level">
                        <option value="public" ${currentUser.privacy_level === 'public' ? 'selected' : ''}>Public</option>
                        <option value="hidden" ${currentUser.privacy_level === 'hidden' ? 'selected' : ''}>Hidden</option>
                        <option value="anonymous" ${currentUser.privacy_level === 'anonymous' ? 'selected' : ''}>Anonymous</option>
                    </select>
                </div>
                <div class="form-group">
                    <label style="display: flex; align-items: center; gap: 8px;">
                        <input type="checkbox" id="encryption-enabled" ${currentUser.encryption_enabled ? 'checked' : ''}>
                        Enable encryption for messages
                    </label>
                </div>
                <div class="form-group">
                    <label style="display: flex; align-items: center; gap: 8px;">
                        <input type="checkbox" id="email-notifications" ${currentUser.email_notifications ? 'checked' : ''}>
                        Receive email notifications
                    </label>
                </div>
                <button class="btn btn-primary" onclick="updatePrivacy()">Save Settings</button>
            </div>
        </div>
    `;
}

function renderCapsulesPage() {
    return `
        <div class="main-content">
            <div class="flex justify-between items-center mb-24">
                <h1 style="font-size: 24px; font-weight: 500;">My Time Capsules</h1>
                <button class="btn btn-primary" onclick="openModal('create-capsule')">+ New Capsule</button>
            </div>
            <div id="my-capsules" class="feed">
                <div class="feed-main">
                    <div class="text-muted text-center">Loading...</div>
                </div>
            </div>
        </div>
    `;
}

function renderPollsPage() {
    return `
        <div class="main-content">
            <div class="flex justify-between items-center mb-24">
                <h1 style="font-size: 24px; font-weight: 500;">Prediction Polls</h1>
                <button class="btn btn-primary" onclick="openModal('create-poll')">+ New Poll</button>
            </div>
            <div id="all-polls" class="feed">
                <div class="feed-main">
                    <div class="text-muted text-center">Loading...</div>
                </div>
            </div>
        </div>
    `;
}

function renderMessagesPage() {
    return `
        <div class="main-content">
            <h1 style="font-size: 24px; font-weight: 500; margin-bottom: 24px;">Messages</h1>
            <div class="card">
                <div class="empty-state">
                    <div class="empty-state-icon">💬</div>
                    <div class="empty-state-title">No messages yet</div>
                    <div class="empty-state-text">Start a conversation with someone!</div>
                </div>
            </div>
        </div>
    `;
}

async function renderWallPage(username) {
    return `
        <div class="main-content">
            <div id="wall-content">
                <div class="text-muted text-center">Loading...</div>
            </div>
        </div>
    `;
}

// Event handlers
async function handleLogin(e) {
    e.preventDefault();
    const username = document.getElementById('login-username').value;
    const password = document.getElementById('login-password').value;
    
    try {
        await login(username, password);
        showToast('Welcome back!', 'success');
        window.location.hash = '#/';
        renderApp();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function handleRegister(e) {
    e.preventDefault();
    const username = document.getElementById('register-username').value;
    const email = document.getElementById('register-email').value;
    const password = document.getElementById('register-password').value;
    
    try {
        await register(username, email, password);
        showToast('Account created! Welcome!', 'success');
        window.location.hash = '#/';
        renderApp();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function updatePrivacy() {
    const privacyLevel = document.getElementById('privacy-level').value;
    const encryptionEnabled = document.getElementById('encryption-enabled').checked;
    const emailNotifications = document.getElementById('email-notifications').checked;
    
    try {
        await api('/users/me/privacy', {
            method: 'PUT',
            body: JSON.stringify({
                privacy_level: privacyLevel,
                encryption_enabled: encryptionEnabled,
                email_notifications: emailNotifications,
                is_anonymous: privacyLevel === 'anonymous'
            })
        });
        showToast('Settings saved!', 'success');
        renderApp();
    } catch (e) {
        showToast('Failed to update: ' + e.message, 'error');
    }
}

// Main render function
async function renderApp() {
    const app = document.getElementById('app');
    const hash = window.location.hash || '#/';
    
    // Check if logged in
    if (!currentUser && authToken) {
        await loadUser();
    }
    
    let content = '';
    let showNav = false;
    
    if (hash === '#/login') {
        content = renderLoginPage();
    } else if (hash === '#/register') {
        content = renderRegisterPage();
    } else if (hash === '#/profile') {
        content = renderProfilePage();
    } else if (hash === '#/capsules') {
        content = renderCapsulesPage();
        showNav = true;
    } else if (hash === '#/polls') {
        content = renderPollsPage();
        showNav = true;
    } else if (hash === '#/messages') {
        content = renderMessagesPage();
        showNav = true;
    } else if (hash.startsWith('#/wall/')) {
        const username = hash.split('/')[2];
        content = await renderWallPage(username);
        showNav = true;
    } else {
        // Home page
        showNav = true;
        content = `
            ${currentUser ? `
                <div class="create-box mb-24">
                    <div class="user-avatar" style="width: 40px; height: 40px;">
                        ${currentUser.avatar_url ? 
                            `<img src="${currentUser.avatar_url}" alt="">` : 
                            getInitials(currentUser.display_name || currentUser.username)}
                    </div>
                    <textarea class="create-box-input" placeholder="What's on your mind? Or create a capsule to the future..." rows="1" onclick="openModal('create-capsule')"></textarea>
                    <button class="btn btn-primary btn-sm" onclick="openModal('create-capsule')">Create</button>
                </div>
            ` : ''}
            <div class="feed">
                <div class="feed-main" id="feed">
                    <div class="text-muted text-center">Loading...</div>
                </div>
                ${renderSidebar()}
            </div>
        `;
    }
    
    app.innerHTML = `
        ${renderHeader()}
        ${showNav && currentUser ? renderNav() : ''}
        ${showNav ? `<main class="main-content">${content}</main>` : content}
        <div class="modal-overlay" id="modal" onclick="closeModal()">
            <div class="modal" onclick="event.stopPropagation()">
                <div class="modal-body" id="modal-body"></div>
            </div>
        </div>
    `;
    
    // Load dynamic content
    if (showNav && currentUser) {
        renderFeed();
        loadSidebar();
    }
}

async function loadSidebar() {
    // Load recommended users
    try {
        const res = await api('/feed/recommendations/users');
        const container = document.getElementById('recommended-users');
        if (container && res.items) {
            container.innerHTML = res.items.slice(0, 5).map(user => `
                <div class="user-recommendation">
                    <div class="user-recommendation-avatar">${getInitials(user.display_name || user.username)}</div>
                    <div class="user-recommendation-info">
                        <div class="user-recommendation-name">${user.display_name || user.username}</div>
                        <div class="user-recommendation-username">@${user.username}</div>
                    </div>
                </div>
            `).join('');
        }
    } catch (e) {}
    
    // Load active polls
    try {
        const res = await api('/feed/polls');
        const container = document.getElementById('active-polls');
        if (container && res.items) {
            container.innerHTML = res.items.slice(0, 3).map(poll => `
                <div style="margin-bottom: 12px; padding-bottom: 12px; border-bottom: 1px solid var(--border);">
                    <div style="font-size: 13px; font-weight: 500;">${poll.question.slice(0, 50)}${poll.question.length > 50 ? '...' : ''}</div>
                    <div style="font-size: 12px; color: var(--text-muted);">${poll.total_votes} predictions</div>
                </div>
            `).join('');
        }
    } catch (e) {}
}

// Initialize
window.addEventListener('hashchange', renderApp);
document.addEventListener('DOMContentLoaded', async () => {
    await loadUser();
    renderApp();
});
