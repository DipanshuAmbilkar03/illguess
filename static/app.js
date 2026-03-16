const contentEl = document.getElementById('content');
const questionActionsEl = document.getElementById('question-actions');
const guessActionsEl = document.getElementById('guess-actions');
const wrongPanelEl = document.getElementById('wrong-guess-panel');
const actualNameEl = document.getElementById('actual-name');

const yesBtn = document.getElementById('yes-btn');
const noBtn = document.getElementById('no-btn');
const dkBtn = document.getElementById('dk-btn');
const correctBtn = document.getElementById('correct-btn');
const wrongBtn = document.getElementById('wrong-btn');
const submitActualBtn = document.getElementById('submit-actual-btn');
const restartBtn = document.getElementById('restart-btn');

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function setLoading(message = 'Loading game...') {
  contentEl.innerHTML = `
    <div class="state-panel">
      <p class="question">${escapeHtml(message)}</p>
    </div>
  `;
}

function setError(message) {
  questionActionsEl.classList.add('hidden');
  guessActionsEl.classList.add('hidden');
  wrongPanelEl.classList.add('hidden');
  restartBtn.classList.remove('hidden');
  restartBtn.textContent = 'Play Again';
  contentEl.innerHTML = `
    <div class="state-panel">
      <p class="question">${escapeHtml(message)}</p>
    </div>
  `;
}

function renderQuestion(data) {
  questionActionsEl.classList.remove('hidden');
  guessActionsEl.classList.add('hidden');
  wrongPanelEl.classList.add('hidden');
  restartBtn.classList.add('hidden');

  const current = Number(data.progress.current) || 1;
  const total = Number(data.progress.total) || 1;
  const percent = Math.max(0, Math.min(100, Math.round((current / total) * 100)));

  contentEl.innerHTML = `
    <div class="question-panel">
      <p class="progress">Question ${current} / ${total}</p>
      <p class="question">${escapeHtml(data.question)}</p>
      <div class="progress-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}">
        <div class="progress-fill" style="width: ${percent}%;"></div>
      </div>
      <p class="meta">Possible matches left: ${escapeHtml(data.remaining_count)}</p>
    </div>
  `;
}

function renderGuess(data) {
  questionActionsEl.classList.add('hidden');
  guessActionsEl.classList.remove('hidden');
  restartBtn.classList.remove('hidden');
  restartBtn.textContent = 'Play Again';

  const confidencePercent = Math.round((data.confidence || 0) * 100);
  contentEl.innerHTML = `
    <div class="result-panel">
      <p class="result-title">I guess your character is:</p>
      <p class="result-name">${escapeHtml(data.guess_name)}</p>
      <div class="divider"></div>
      <p class="result-meta">Profession: ${escapeHtml(data.guess_profession)}</p>
      <p class="result-meta">Confidence: ${escapeHtml(confidencePercent)}%</p>
    </div>
  `;
}

async function startGame() {
  setLoading('Starting IllGuess...');

  try {
    const response = await fetch('/api/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' }
    });

    if (!response.ok) {
      throw new Error('Could not start the game.');
    }

    const data = await response.json();
    handleServerState(data);
  } catch (error) {
    setError(error.message || 'Something went wrong while starting the game.');
  }
}

async function submitAnswer(answer) {
  try {
    const response = await fetch('/api/answer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answer })
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || 'Could not submit answer.');
    }

    handleServerState(data);
  } catch (error) {
    setError(error.message || 'Something went wrong while submitting answer.');
  }
}

async function submitGuessFeedback(correct, actualName = '') {
  try {
    const response = await fetch('/api/guess-feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        correct,
        actual_name: actualName
      })
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || 'Could not save feedback.');
    }

    wrongPanelEl.classList.add('hidden');
    restartBtn.classList.remove('hidden');
    restartBtn.textContent = 'Play Again';
    contentEl.innerHTML = `
      <div class="state-panel">
        <p class="question">${escapeHtml(data.message)}</p>
      </div>
    `;
  } catch (error) {
    setError(error.message || 'Something went wrong while saving feedback.');
  }
}

function handleServerState(data) {
  if (data.type === 'question') {
    renderQuestion(data);
    return;
  }

  if (data.type === 'guess') {
    renderGuess(data);
    return;
  }

  setError('Unexpected response from server.');
}

yesBtn.addEventListener('click', () => submitAnswer('yes'));
noBtn.addEventListener('click', () => submitAnswer('no'));
dkBtn.addEventListener('click', () => submitAnswer('dont_know'));

correctBtn.addEventListener('click', () => {
  submitGuessFeedback(true);
});

wrongBtn.addEventListener('click', () => {
  wrongPanelEl.classList.remove('hidden');
});

submitActualBtn.addEventListener('click', () => {
  const actualName = actualNameEl.value.trim();
  if (!actualName) {
    setError('Please enter the character name before submitting.');
    return;
  }

  submitGuessFeedback(false, actualName);
  actualNameEl.value = '';
});

restartBtn.addEventListener('click', () => {
  wrongPanelEl.classList.add('hidden');
  startGame();
});

startGame();
