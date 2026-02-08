/**
 * UAT Gateway - Frontend Application
 * Epic 7: Neobrutalist Web UI
 *
 * Single-page application for managing UAT tests, viewing results,
 * and monitoring test execution in real-time.
 */

// ===== CONFIGURATION =====
const CONFIG = {
    apiBaseUrl: localStorage.getItem('uat_api_url') || window.location.origin,
    refreshInterval: parseInt(localStorage.getItem('uat_refresh_interval') || '10000'),
    autoRefresh: localStorage.getItem('uat_auto_refresh') !== 'false',
};

// ===== STATE =====
const state = {
    currentPage: 'projects',
    projects: [],
    testRuns: [],
    currentTestRun: null,
    refreshTimer: null,
    theme: localStorage.getItem('uat_theme') || 'light',
};

// ===== API CLIENT =====
const api = {
    async request(endpoint, options = {}) {
        const url = `${CONFIG.apiBaseUrl}${endpoint}`;
        const headers = {
            'Content-Type': 'application/json',
            ...options.headers,
        };

        try {
            const response = await fetch(url, { ...options, headers });
            if (!response.ok) {
                throw new Error(`API Error: ${response.status} ${response.statusText}`);
            }
            return await response.json();
        } catch (error) {
            console.error('API request failed:', error);
            showToast(error.message, 'error');
            throw error;
        }
    },

    // Projects
    async getProjects() {
        return this.request('/api/projects');
    },

    async createProject(data) {
        return this.request('/api/projects', {
            method: 'POST',
            body: JSON.stringify(data),
        });
    },

    async deleteProject(projectId) {
        return this.request(`/api/projects/${projectId}`, {
            method: 'DELETE',
        });
    },

    async uploadSpec(projectId, file) {
        const formData = new FormData();
        formData.append('file', file);

        const response = await fetch(`${CONFIG.apiBaseUrl}/api/projects/${projectId}/specs`, {
            method: 'POST',
            body: formData,
        });

        if (!response.ok) {
            throw new Error(`Upload failed: ${response.statusText}`);
        }

        return response.json();
    },

    // Test Runs
    async getTests(filters = {}) {
        // Filter out undefined and empty values before creating URLSearchParams
        const cleanFilters = Object.fromEntries(
            Object.entries(filters).filter(([key, value]) =>
                value !== undefined && value !== null && value !== ''
            )
        );
        const params = new URLSearchParams(cleanFilters);
        const queryString = params.toString();
        return this.request(`/api/tests${queryString ? '?' + queryString : ''}`);
    },

    async getTest(testId) {
        return this.request(`/api/tests/${testId}`);
    },

    async runTest(data) {
        return this.request('/api/tests/run', {
            method: 'POST',
            body: JSON.stringify(data),
        });
    },

    async stopTest(testId) {
        return this.request(`/api/tests/${testId}/stop`, {
            method: 'POST',
        });
    },

    async getTestFailures(testId) {
        return this.request(`/api/tests/${testId}/failures`);
    },

    async exportTest(testId) {
        return this.request(`/api/tests/${testId}/export`);
    },

    // Health
    async getHealth() {
        return this.request('/health');
    },
};

// ===== UI FUNCTIONS =====
function showPage(pageName) {
    // Update navigation
    document.querySelectorAll('.nav-item').forEach(item => {
        item.classList.remove('active');
        if (item.dataset.page === pageName) {
            item.classList.add('active');
        }
    });

    // Update page visibility
    document.querySelectorAll('.page').forEach(page => {
        page.classList.remove('active');
    });
    const targetPage = document.getElementById(`${pageName}-page`);
    if (targetPage) {
        targetPage.classList.add('active');
    }

    // Update title
    const titles = {
        projects: 'Projects',
        tests: 'Test Runs',
        results: 'Results',
        settings: 'Settings',
    };
    document.getElementById('page-title').textContent = titles[pageName] || 'UAT Gateway';

    state.currentPage = pageName;

    // Load page content
    loadPageContent(pageName);
}

async function loadPageContent(pageName) {
    switch (pageName) {
        case 'projects':
            await loadProjects();
            break;
        case 'tests':
            await loadTestRuns();
            break;
        case 'results':
            await loadResults();
            break;
        case 'settings':
            loadSettings();
            break;
    }
}

async function loadProjects() {
    try {
        const response = await api.getProjects();
        const projects = response.projects || []; // Handle paginated response
        state.projects = projects;
        renderProjects(projects);

        // Update test run filter
        const filterSelect = document.getElementById('test-project-filter');
        filterSelect.innerHTML = '<option value="">All Projects</option>';
        projects.forEach(project => {
            const option = document.createElement('option');
            option.value = project.id;
            option.textContent = project.name;
            filterSelect.appendChild(option);
        });
    } catch (error) {
        console.error('Failed to load projects:', error);
    }
}

function renderProjects(projects) {
    const grid = document.getElementById('projects-grid');
    const emptyState = document.getElementById('projects-empty');

    if (projects.length === 0) {
        grid.style.display = 'none';
        emptyState.style.display = 'block';
        return;
    }

    grid.style.display = 'grid';
    emptyState.style.display = 'none';

    grid.innerHTML = projects.map(project => `
        <div class="project-card" onclick="viewProject('${project.id}')">
            <div class="project-card-header">
                <div class="project-card-title">${escapeHtml(project.name)}</div>
                <button class="project-card-menu" onclick="event.stopPropagation()">•••</button>
            </div>
            ${project.description ? `<div class="project-card-description">${escapeHtml(project.description)}</div>` : ''}
            <div class="project-card-stats">
                <div class="project-stat">
                    <div class="project-stat-value">${project.specs_count || 0}</div>
                    <div class="project-stat-label">Specs</div>
                </div>
                <div class="project-stat">
                    <div class="project-stat-value">${project.tests_count || 0}</div>
                    <div class="project-stat-label">Tests</div>
                </div>
            </div>
        </div>
    `).join('');
}

async function loadTestRuns() {
    try {
        const projectFilter = document.getElementById('test-project-filter').value;
        const statusFilter = document.getElementById('test-status-filter').value;

        const response = await api.getTests({
            project_id: projectFilter || undefined,
            status: statusFilter || undefined,
        });

        const tests = response.tests || []; // Handle paginated response
        state.testRuns = tests;
        renderTestRuns(tests);
    } catch (error) {
        console.error('Failed to load test runs:', error);
    }
}

function renderTestRuns(tests) {
    const list = document.getElementById('test-runs-list');

    if (tests.length === 0) {
        list.innerHTML = `
            <div class="empty-state">
                <svg width="64" height="64" viewBox="0 0 64 64" fill="none">
                    <path d="M32 8L8 20v24l24 12 24-12V20L32 8z" stroke="currentColor" stroke-width="2"/>
                </svg>
                <h3>No test runs found</h3>
                <p>Run a test to see results here</p>
            </div>
        `;
        return;
    }

    list.innerHTML = tests.map(test => `
        <div class="test-run-card" onclick="viewTestRun('${test.id}')">
            <div class="test-run-status ${test.status}"></div>
            <div class="test-run-info">
                <div class="test-run-title">${escapeHtml(test.project_name || 'Unknown Project')} - ${escapeHtml(test.spec_name || 'Unknown Spec')}</div>
                <div class="test-run-meta">
                    ${formatDate(test.created_at)} • ${test.duration_seconds ? `${test.duration_seconds}s` : 'Running...'}
                </div>
            </div>
            <div class="test-run-actions">
                ${test.status === 'running' || test.status === 'queued' ? `
                    <button class="btn btn-sm btn-danger" onclick="event.stopPropagation(); stopTestRun('${test.id}')">
                        Stop
                    </button>
                ` : `
                    <button class="btn btn-sm btn-secondary" onclick="event.stopPropagation(); exportTestRun('${test.id}')">
                        Export
                    </button>
                `}
            </div>
        </div>
    `).join('');
}

async function loadResults() {
    try {
        const response = await api.getTests({ limit: 100 });
        const tests = response.tests || []; // Handle paginated response

        // Calculate stats
        const total = tests.length;
        const completed = tests.filter(t => t.status === 'completed');
        const passed = completed.filter(t => !t.journeys_failed || t.journeys_failed === 0).length;
        const failed = total - passed;
        const passRate = total > 0 ? Math.round((passed / total) * 100) : 0;

        document.getElementById('stat-total').textContent = total;
        document.getElementById('stat-passed').textContent = passed;
        document.getElementById('stat-failed').textContent = failed;
        document.getElementById('stat-rate').textContent = `${passRate}%`;

        // Simple chart visualization
        renderPieChart(passed, failed);
        renderBarChart(tests);
    } catch (error) {
        console.error('Failed to load results:', error);
    }
}

function renderPieChart(passed, failed) {
    const total = passed + failed;
    const passedPercent = total > 0 ? (passed / total) * 100 : 0;
    const failedPercent = total > 0 ? (failed / total) * 100 : 0;

    document.getElementById('pie-chart').innerHTML = `
        <div style="display: flex; align-items: center; gap: 24px;">
            <svg width="150" height="150" viewBox="0 0 150 150">
                <circle cx="75" cy="75" r="60" fill="none" stroke="#e5e5e5" stroke-width="30"/>
                <circle cx="75" cy="75" r="60" fill="none" stroke="#22c55e" stroke-width="30"
                    stroke-dasharray="${passedPercent * 3.77} 377"
                    stroke-dashoffset="0"
                    transform="rotate(-90 75 75)"/>
            </svg>
            <div>
                <div style="font-size: 24px; font-weight: bold;">${total}</div>
                <div style="font-size: 14px; color: #737373;">Total Tests</div>
            </div>
        </div>
        <div style="margin-top: 16px;">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
                <div style="width: 16px; height: 16px; background: #22c55e; border: 2px solid #000;"></div>
                <span>Passed: ${passed} (${Math.round(passedPercent)}%)</span>
            </div>
            <div style="display: flex; align-items: center; gap: 8px;">
                <div style="width: 16px; height: 16px; background: #ef4444; border: 2px solid #000;"></div>
                <span>Failed: ${failed} (${Math.round(failedPercent)}%)</span>
            </div>
        </div>
    `;
}

function renderBarChart(tests) {
    // Group by date and calculate durations
    const byDate = {};
    tests.forEach(test => {
        if (test.duration_seconds) {
            const date = new Date(test.created_at).toLocaleDateString();
            byDate[date] = (byDate[date] || 0) + test.duration_seconds;
        }
    });

    const dates = Object.keys(byDate).slice(-7);
    const maxDuration = Math.max(...Object.values(byDate), 1);

    document.getElementById('bar-chart').innerHTML = `
        <div style="display: flex; align-items: flex-end; gap: 8px; height: 200px;">
            ${dates.map(date => {
                const duration = byDate[date];
                const height = (duration / maxDuration) * 100;
                return `
                    <div style="flex: 1; display: flex; flex-direction: column; align-items: center;">
                        <div style="font-size: 12px; margin-bottom: 4px;">${Math.round(duration)}s</div>
                        <div style="width: 100%; height: ${height}%; background: #3b82f6; border: 2px solid #000; min-height: 4px;"></div>
                        <div style="font-size: 11px; margin-top: 4px; text-align: center;">${date.split('/').slice(0, 2).join('/')}</div>
                    </div>
                `;
            }).join('')}
        </div>
        ${dates.length === 0 ? '<div style="text-align: center; color: #737373;">No data available</div>' : ''}
    `;
}

function loadSettings() {
    document.getElementById('api-url').value = CONFIG.apiBaseUrl;
    document.getElementById('auto-refresh').checked = CONFIG.autoRefresh;
    document.getElementById('refresh-interval').value = CONFIG.refreshInterval / 1000;
}

// ===== PROJECT ACTIONS =====
async function createProject(name, description) {
    try {
        await api.createProject({ name, description });
        showToast('Project created successfully', 'success');
        closeModal();
        await loadProjects();
    } catch (error) {
        showToast('Failed to create project', 'error');
    }
}

async function viewProject(projectId) {
    // TODO: Show project details page
    console.log('View project:', projectId);
}

// ===== TEST ACTIONS =====
async function runTest(specId) {
    try {
        const result = await api.runTest({ spec_id: specId });
        showToast('Test started', 'success');
        state.currentTestRun = result.test_id;

        if (CONFIG.autoRefresh) {
            startAutoRefresh();
        }
    } catch (error) {
        showToast('Failed to start test', 'error');
    }
}

async function stopTestRun(testId) {
    try {
        await api.stopTest(testId);
        showToast('Test stopped', 'success');
        await loadTestRuns();
    } catch (error) {
        showToast('Failed to stop test', 'error');
    }
}

async function viewTestRun(testId) {
    try {
        const test = await api.getTest(testId);
        showTestDetails(test);
    } catch (error) {
        showToast('Failed to load test details', 'error');
    }
}

async function exportTestRun(testId) {
    try {
        const data = await api.exportTest(testId);
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `test-${testId}.json`;
        a.click();
        URL.revokeObjectURL(url);
        showToast('Export successful', 'success');
    } catch (error) {
        showToast('Failed to export test', 'error');
    }
}

function showTestDetails(test) {
    const content = document.getElementById('test-details-content');
    content.innerHTML = `
        <div style="margin-bottom: 16px;">
            <h4 style="font-weight: bold; margin-bottom: 8px;">${escapeHtml(test.spec_name || 'Unknown Spec')}</h4>
            <div style="display: flex; gap: 24px; font-size: 14px;">
                <div><strong>Status:</strong> <span style="text-transform: capitalize;">${test.status}</span></div>
                <div><strong>Duration:</strong> ${test.duration_seconds ? `${test.duration_seconds}s` : 'N/A'}</div>
                <div><strong>Started:</strong> ${formatDate(test.created_at)}</div>
            </div>
        </div>

        <div style="margin-bottom: 16px;">
            <h5 style="font-weight: bold; margin-bottom: 8px;">Results</h5>
            <div style="display: flex; gap: 24px;">
                <div><strong>Journeys Passed:</strong> ${test.journeys_passed || 0}</div>
                <div><strong>Journeys Failed:</strong> ${test.journeys_failed || 0}</div>
            </div>
        </div>

        ${test.status === 'failed' ? `
            <div>
                <h5 style="font-weight: bold; margin-bottom: 8px;">Failures</h5>
                <div style="background: #fee2e2; border: 2px solid #000; border-radius: 4px; padding: 12px;">
                    <button class="btn btn-sm btn-secondary" onclick="loadTestFailures('${test.id}')">View Failures</button>
                </div>
            </div>
        ` : ''}

        <div style="margin-top: 16px; padding-top: 16px; border-top: 2px solid #e5e5e5;">
            <button class="btn btn-secondary" onclick="exportTestRun('${test.id}')">Export JSON</button>
        </div>
    `;

    openModal('test-details-modal');
}

async function loadTestFailures(testId) {
    try {
        const failures = await api.getTestFailures(testId);
        console.log('Failures:', failures);
        // TODO: Display failures in a nice format
    } catch (error) {
        showToast('Failed to load failures', 'error');
    }
}

// ===== MODALS =====
function openModal(modalId) {
    document.getElementById('modal-overlay').classList.add('active');
    document.querySelectorAll('.modal').forEach(modal => modal.style.display = 'none');
    document.getElementById(modalId).style.display = 'flex';
}

function closeModal() {
    document.getElementById('modal-overlay').classList.remove('active');
}

// ===== TOAST NOTIFICATIONS =====
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `<div class="toast-content">${escapeHtml(message)}</div>`;
    container.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 3000);
}

// ===== AUTO REFRESH =====
function startAutoRefresh() {
    if (state.refreshTimer) {
        clearInterval(state.refreshTimer);
    }

    state.refreshTimer = setInterval(async () => {
        if (state.currentPage === 'tests') {
            await loadTestRuns();
        } else if (state.currentPage === 'results') {
            await loadResults();
        }
    }, CONFIG.refreshInterval);
}

function stopAutoRefresh() {
    if (state.refreshTimer) {
        clearInterval(state.refreshTimer);
        state.refreshTimer = null;
    }
}

// ===== THEME =====
function setTheme(theme) {
    document.body.dataset.theme = theme;
    localStorage.setItem('uat_theme', theme);
    state.theme = theme;

    const themeCss = document.getElementById('theme-css');
    const sunIcon = document.querySelector('.sun-icon');
    const moonIcon = document.querySelector('.moon-icon');

    if (theme === 'dark') {
        themeCss.disabled = false;
        sunIcon.style.display = 'none';
        moonIcon.style.display = 'block';
    } else {
        themeCss.disabled = true;
        sunIcon.style.display = 'block';
        moonIcon.style.display = 'none';
    }
}

function toggleTheme() {
    setTheme(state.theme === 'light' ? 'dark' : 'light');
}

// ===== HEALTH CHECK =====
async function checkApiHealth() {
    try {
        const health = await api.getHealth();
        const statusDot = document.querySelector('.status-dot');
        const statusText = document.querySelector('.status-text');

        if (health.status === 'healthy' || health.status === 'degraded') {
            statusDot.classList.remove('disconnected');
            statusText.textContent = 'Connected';
        } else {
            statusDot.classList.add('disconnected');
            statusText.textContent = 'Disconnected';
        }
    } catch (error) {
        const statusDot = document.querySelector('.status-dot');
        const statusText = document.querySelector('.status-text');
        statusDot.classList.add('disconnected');
        statusText.textContent = 'Disconnected';
    }
}

// ===== UTILITY FUNCTIONS =====
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleString();
}

// ===== EVENT LISTENERS =====
document.addEventListener('DOMContentLoaded', () => {
    // Initialize theme
    setTheme(state.theme);

    // Navigation
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            showPage(item.dataset.page);
        });
    });

    // Theme toggle
    document.getElementById('theme-toggle').addEventListener('click', toggleTheme);

    // Mobile menu toggle
    document.getElementById('menu-toggle').addEventListener('click', () => {
        document.querySelector('.sidebar').classList.toggle('open');
    });

    // New project button
    document.getElementById('new-project-btn').addEventListener('click', () => {
        openModal('new-project-modal');
    });

    // New project form
    document.getElementById('new-project-form').addEventListener('submit', (e) => {
        e.preventDefault();
        const name = document.getElementById('project-name').value;
        const description = document.getElementById('project-description').value;
        createProject(name, description);
    });

    // Modal close buttons
    document.querySelectorAll('.modal-close, .modal-cancel').forEach(btn => {
        btn.addEventListener('click', closeModal);
    });

    document.getElementById('modal-overlay').addEventListener('click', (e) => {
        if (e.target.id === 'modal-overlay') {
            closeModal();
        }
    });

    // Project search
    document.getElementById('project-search').addEventListener('input', (e) => {
        const query = e.target.value.toLowerCase();
        const filtered = state.projects.filter(p =>
            p.name.toLowerCase().includes(query) ||
            (p.description && p.description.toLowerCase().includes(query))
        );
        renderProjects(filtered);
    });

    // Test filters
    document.getElementById('test-project-filter').addEventListener('change', loadTestRuns);
    document.getElementById('test-status-filter').addEventListener('change', loadTestRuns);

    // Settings
    document.getElementById('save-api-settings').addEventListener('click', () => {
        const apiUrl = document.getElementById('api-url').value;
        localStorage.setItem('uat_api_url', apiUrl);
        CONFIG.apiBaseUrl = apiUrl;
        showToast('Settings saved', 'success');
    });

    document.getElementById('auto-refresh').addEventListener('change', (e) => {
        localStorage.setItem('uat_auto_refresh', e.target.checked);
        CONFIG.autoRefresh = e.target.checked;

        if (e.target.checked) {
            startAutoRefresh();
        } else {
            stopAutoRefresh();
        }
    });

    document.getElementById('refresh-interval').addEventListener('change', (e) => {
        localStorage.setItem('uat_refresh_interval', e.target.value * 1000);
        CONFIG.refreshInterval = e.target.value * 1000;

        if (CONFIG.autoRefresh) {
            startAutoRefresh();
        }
    });

    // Cleanup button
    document.getElementById('cleanup-old-data').addEventListener('click', async () => {
        if (confirm('Are you sure you want to delete old test results?')) {
            // TODO: Implement cleanup API call
            showToast('Cleanup feature coming soon', 'info');
        }
    });

    // Initial load
    loadProjects();
    checkApiHealth();

    // Periodic health check
    setInterval(checkApiHealth, 30000);

    // Start auto refresh if enabled
    if (CONFIG.autoRefresh) {
        startAutoRefresh();
    }
});

// Keyboard shortcuts
document.addEventListener('keydown', (e) => {
    // Escape to close modal
    if (e.key === 'Escape') {
        closeModal();
    }

    // Ctrl/Cmd + K to focus search
    if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        document.getElementById('project-search').focus();
    }
});
