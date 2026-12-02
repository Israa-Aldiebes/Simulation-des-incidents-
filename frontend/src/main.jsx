import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import axios from 'axios';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import './style.css';

const incidents = ['Ransomware', 'Phishing', 'Fuite de données', 'Compromission de compte administrateur', 'DDoS', 'Indisponibilité de système'];
const roles = { participant: 'Participant', encadrant: 'Encadrant', admin: 'Administrateur' };
const initialExercise = { incident: incidents[0], sector: 'Santé', difficulty: 'Intermédiaire', count: 4 };
const formatDate = value => new Date(value).toLocaleString('fr-FR');
const api = axios.create({ baseURL: '/api' });
api.interceptors.request.use(config => {
  const stored = sessionStorage.getItem('cybertabletop');
  if (stored) config.headers.Authorization = 'Bearer ' + JSON.parse(stored).token;
  return config;
});

function useRequest() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function run(work) {
    setBusy(true);
    setError('');
    try { await work(); }
    catch (e) {
      const detail = e.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : Array.isArray(detail)
        ? detail.map(item => item.loc.at(-1) + ' — ' + item.msg).join(' · ')
        : 'La requête a échoué. Vérifiez que FastAPI est démarré.');
    } finally { setBusy(false); }
  }
  return { busy, error, run };
}

const usernamePattern = /^[a-z][a-z0-9_.-]{2,31}$/;
const demoPassword = 'Demo-Cyber!2026';
const usernameHint = '3 à 32 caractères. Commencez par une lettre minuscule. Chiffres, points, tirets et tirets bas sont autorisés.';

function Login({ onLogin, mode }) {
  const [registering, setRegistering] = useState(false);
  const [confirmation, setConfirmation] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  function clearError(field) {
    setErrors(previous => ({ ...previous, [field]: '', form: '' }));
  }

  async function submit(event) {
    event.preventDefault();
    const normalizedUsername = username.trim().toLowerCase();
    const nextErrors = {};
    if (!normalizedUsername) nextErrors.username = 'Saisissez votre identifiant.';
    else if (!usernamePattern.test(normalizedUsername)) nextErrors.username = usernameHint;
    if (!password) nextErrors.password = 'Saisissez votre mot de passe.';
    else if (password.length < 12 || password.length > 128) nextErrors.password = 'Utilisez entre 12 et 128 caractères.';
    if (registering && confirmation !== password) nextErrors.confirmation = 'Les mots de passe doivent correspondre.';
    setErrors(nextErrors);
    const invalidField = Object.keys(nextErrors)[0];
    if (invalidField) {
      event.currentTarget.elements.namedItem(invalidField).focus();
      return;
    }
    setBusy(true);
    try {
      const response = await api.post(registering ? '/auth/register' : '/auth/login', { username: normalizedUsername, password });
      onLogin(response.data);
    } catch (error) {
      const status = error.response?.status;
      if (status === 409) setErrors({ username: 'Cet identifiant est indisponible. Choisissez-en un autre.' });
      else if (status === 401) setErrors({ form: 'Identifiant ou mot de passe incorrect.' });
      else if (status === 422) setErrors({ form: 'Vérifiez le format de votre identifiant et de votre mot de passe.' });
      else setErrors({ form: 'Le service de connexion est indisponible. Vérifiez que FastAPI est démarré.' });
    } finally {
      setBusy(false);
    }
  }

  function useDemoAccount(account) {
    setUsername(account);
    setPassword(demoPassword);
    setShowPassword(false);
    setErrors({});
  }

  return <main className="login-layout">
    <section className="login-intro" aria-labelledby="login-brand">
      <span className="brand-mark" aria-hidden="true">CT</span>
      <p className="eyebrow">SIMULATION DE CYBERCRISE</p>
      <h1 id="login-brand">CyberTabletop <span>AI</span></h1>
      <p>Entraînez votre cellule de crise à prendre des décisions face à un incident fictif.</p>
      <small>Khadija Zaafa et Israa · Master 2 AI Systems Engineering</small>
    </section>
    <section className="panel login-form" aria-labelledby="login-title">
      <h2 id="login-title">{registering ? 'Créer un compte' : 'Connexion'}</h2>
      <p className="login-subtitle">{registering ? 'Inscrivez-vous pour jouer et retrouver vos simulations.' : 'Accédez à votre espace de simulation.'}</p>
      <form onSubmit={submit} noValidate aria-busy={busy}>
        <div className="login-field">
          <label htmlFor="login-username">Identifiant</label>
          <input id="login-username" name="username" autoComplete="username" autoCapitalize="none"
            spellCheck={false} required placeholder="participant" value={username} disabled={busy}
            aria-invalid={Boolean(errors.username)} aria-describedby={errors.username ? 'login-username-error' : undefined}
            onChange={event => { setUsername(event.target.value); clearError('username'); }} />
          {errors.username && <p id="login-username-error" className="field-error" role="alert">{errors.username}</p>}
        </div>
        <div className="login-field">
          <label htmlFor="login-password">Mot de passe</label>
          <div className="password-control">
            <input id="login-password" name="password" type={showPassword ? 'text' : 'password'}
              autoComplete={registering ? 'new-password' : 'current-password'} required value={password} disabled={busy}
              aria-invalid={Boolean(errors.password)} aria-describedby={errors.password ? 'login-password-error' : undefined}
              onChange={event => { setPassword(event.target.value); clearError('password'); }} />
            <button type="button" className="password-toggle" aria-controls="login-password"
              onClick={() => setShowPassword(previous => !previous)}>{showPassword ? 'Masquer' : 'Afficher'}</button>
          </div>
          {errors.password && <p id="login-password-error" className="field-error" role="alert">{errors.password}</p>}
        </div>
        {registering && <div className="login-field">
          <label htmlFor="login-confirmation">Confirmer le mot de passe</label>
          <input id="login-confirmation" name="confirmation" type="password" autoComplete="new-password"
            required disabled={busy} value={confirmation} aria-invalid={Boolean(errors.confirmation)}
            aria-describedby={errors.confirmation ? 'login-confirmation-error' : undefined}
            onChange={event => { setConfirmation(event.target.value); clearError('confirmation'); }} />
          {errors.confirmation && <p id="login-confirmation-error" className="field-error" role="alert">{errors.confirmation}</p>}
        </div>}
        {errors.form && <p className="error" role="alert">{errors.form}</p>}
        <button className="login-submit" disabled={busy}>{busy ? 'Veuillez patienter…' : registering ? 'Créer mon compte' : 'Se connecter'}</button>
      </form>
      <button className="secondary auth-switch" type="button" disabled={busy} onClick={() => {
        setRegistering(!registering);
        setPassword('');
        setConfirmation('');
        setShowPassword(false);
        setErrors({});
      }}>{registering ? 'Revenir à la connexion' : 'Créer un compte'}</button>
      {!registering && mode?.mode === 'demo' && mode.database === 'sqlite' && <div className="login-demo">
        <h3>Comptes de démonstration</h3>
        <p>Choisissez un rôle pour préremplir le formulaire.</p>
        <div className="login-demo-actions">
          {Object.entries(roles).map(([account, label]) =>
            <button type="button" className="secondary" disabled={busy} key={account}
              aria-pressed={username === account && password === demoPassword}
              onClick={() => useDemoAccount(account)}>{label}</button>)}
        </div>
      </div>}
    </section>
  </main>;
}

function NewExercise({ onStart, busy }) {
  const [form, setForm] = useState(initialExercise);
  const update = (key, value) => setForm({ ...form, [key]: value });
  return <form className="panel form-grid" onSubmit={e => { e.preventDefault(); onStart(form); }}>
    <label>Incident<select value={form.incident} onChange={e => update('incident', e.target.value)}>
      {incidents.map(item => <option key={item}>{item}</option>)}</select></label>
    <label>Secteur<input required minLength={2} maxLength={80} value={form.sector} onChange={e => update('sector', e.target.value)} /></label>
    <label>Difficulté<select value={form.difficulty} onChange={e => update('difficulty', e.target.value)}>
      {['Débutant', 'Intermédiaire', 'Avancé'].map(item => <option key={item}>{item}</option>)}</select></label>
    <label>Nombre d’événements<input type="number" min="2" max="8" required value={form.count} onChange={e => update('count', e.target.valueAsNumber)} /></label>
    <button disabled={busy}>Lancer l’exercice</button>
  </form>;
}

function Dashboard({ history, statistics, onOpen }) {
  const completed = history.filter(item => item.score !== null);
  const scores = completed.slice(0, 12).reverse().map((item, i) => ({ position: i + 1, score: item.score }));
  return <>
    <div className="metrics">
      <article className="panel"><span>Exercices</span><strong>{history.length}</strong></article>
      <article className="panel"><span>Terminés</span><strong>{completed.length}</strong></article>
      <article className="panel"><span>Score moyen</span><strong>{completed.length ? (completed.reduce((sum, item) => sum + item.score, 0) / completed.length).toFixed(1) + ' / 100' : '—'}</strong></article>
    </div>
    {!!scores.length && <section className="panel"><h2>Derniers scores</h2>
      <div className="chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={scores}>
        <CartesianGrid stroke="#263a50" vertical={false} /><XAxis dataKey="position" stroke="#aabccc" />
        <YAxis domain={[0, 100]} stroke="#aabccc" /><Tooltip labelFormatter={n => 'Exercice ' + n} />
        <Bar name="Score / 100" dataKey="score" fill="#60e4cf" radius={[5, 5, 0, 0]} />
      </BarChart></ResponsiveContainer></div>
      <div className="table-scroll"><table><thead><tr><th>Incident</th><th>Exercices</th><th>Terminés</th><th>Score moyen</th></tr></thead>
        <tbody>{statistics.map(item => <tr key={item.incident}><td>{item.incident}</td><td>{item.total}</td><td>{item.completed}</td><td>{item.average ?? '—'}</td></tr>)}</tbody></table></div>
    </section>}
    <section className="panel"><h2>Historique</h2>
      {history.length ? <ul className="records">{history.map(item => <li key={item.id}>
        <div><strong>{item.title}</strong><small>{item.participant} · {formatDate(item.created_at)}</small></div>
        <span className={item.score === null ? 'status open' : 'status'}>{item.status}{item.score !== null && ' · ' + item.score + ' / 100'}</span>
        <button className="secondary" onClick={() => onOpen(item.id)}>{item.score === null ? 'Ouvrir' : 'Consulter'}</button>
      </li>)}</ul> : <p className="muted">Aucune simulation enregistrée.</p>}
    </section>
  </>;
}

function Exercise({ data, busy, onDecision, onPdf, mode }) {
  const [decision, setDecision] = useState('');
  useEffect(() => setDecision(''), [data.id, data.event?.index]);
  const evaluation = data.evaluation;
  const report = data.report;
  return <>
    <section className="panel"><p className="eyebrow">{data.organization}</p><h2>{data.title}</h2>
      <p>{data.context}</p><p>{data.description}</p>
      <details><summary>Objectifs pédagogiques</summary><ul>{data.objectives.map(item => <li key={item}>{item}</li>)}</ul></details>
      <p className="muted">Scénario · {data.providers.scénario}</p>
      {data.history.length > 0 && <p className="muted">Simulation · {[...new Set(data.history.map(item => item.provider))].join(', ')}</p>}
      {evaluation && <p className="muted">Évaluation · {data.providers.évaluation?.join(', ')} | Rapport · {data.providers.rapport}</p>}
    </section>
    {data.event && <section className="panel active-panel">
      <div className="event-meta"><span>Événement {data.event.index + 1} sur {data.count}</span><span>T+{data.event.minute} min fictives</span></div>
      <progress value={data.event.index + 1} max={data.count} aria-label="Avancement de l’exercice" />
      <h2>{data.event.title}</h2><p className="prewrap">{data.event.brief}</p>
      {data.history.length > 0 && <div className="note">{data.history.at(-1).consequence}
        {data.event.follow_up && <p className="follow-up">{data.event.follow_up}</p>}</div>}
      {data.can_decide && <form onSubmit={e => { e.preventDefault(); onDecision({ event: data.event.index, text: decision }); }}>
        <label>Votre décision<textarea required minLength={5} maxLength={2500} rows={5} value={decision}
          onChange={e => setDecision(e.target.value)} placeholder="Décrivez les actions que vous priorisez et leur justification." /></label>
        {['auto', 'groq'].includes(mode?.mode) && <small>Les décisions fictives peuvent être transmises à Groq. Utilisez des données inventées.</small>}
        <button disabled={busy || decision.trim().length < 5}>Enregistrer la décision</button>
      </form>}
    </section>}
    {evaluation && <><div className="metrics">
      <article className="panel"><span>Score</span><strong>{evaluation.score} / 100</strong></article>
      <article className="panel"><span>Conformité</span><strong>{evaluation.compliance} %</strong></article>
      <article className="panel"><span>Délai moyen réel</span><strong>{evaluation.average_seconds} s</strong></article>
    </div><section className="panel"><div className="section-heading"><h2>Rapport post-mortem</h2>
      <button onClick={onPdf} disabled={busy}>Télécharger le PDF</button></div>
      <p>{report.summary}</p><small>Durée totale réelle · {evaluation.total_seconds} s | Durée fictive · {evaluation.fictional_minutes} min | Rédaction · {report.provider}</small>
      {[['Réussites', report.strengths], ['Lacunes', report.gaps], ['Recommandations', report.recommendations]].map(([title, items]) =>
        <div key={title}><h3>{title}</h3>{items.length ? <ul>{items.map((item, index) => <li key={index}>{item}</li>)}</ul> : <p className="muted">Aucun élément relevé.</p>}</div>)}
      <h3>Références documentaires</h3>
      {report.references.length ? report.references.map((item, index) => <details key={index}><summary>{item.document} · page {item.page}</summary><p>{item.passage}</p></details>) : <p className="muted">Aucun passage documentaire associé.</p>}
    </section></>}
    {data.history.length > 0 && <section className="panel"><h2>Journal de l’exercice</h2>
      {data.history.map((item, i) => <details key={i}><summary>{evaluation?.details[i].event || 'Événement ' + (i + 1)} · {formatDate(item.answered)}</summary>
        <p className="prewrap">{item.text}</p><p>{item.consequence} <small>({item.provider})</small></p>
        {evaluation && <p>{evaluation.details[i].seconds} s · {evaluation.details[i].score} / 100 · {evaluation.details[i].feedback} <small>Évaluation · {evaluation.details[i].provider}</small></p>}
        {evaluation?.details[i].references?.map((source, index) => <p key={index} className="muted">{source.document} · page {source.page}</p>)}
      </details>)}</section>}
  </>;
}

function Accounts({ users, create, busy }) {
  const empty = { username: '', password: '', role: 'participant' };
  const [form, setForm] = useState(empty);
  return <><form className="panel form-grid" onSubmit={event => {
    event.preventDefault(); create(form, () => setForm(empty));
  }}>
    <label>Identifiant<input value={form.username} pattern="[a-z][a-z0-9_.-]{2,31}" required onChange={e => setForm({ ...form, username: e.target.value })} /></label>
    <label>Mot de passe initial<input type="password" value={form.password} minLength={12} maxLength={128} required onChange={e => setForm({ ...form, password: e.target.value })} /></label>
    <label>Rôle<select value={form.role} onChange={e => setForm({ ...form, role: e.target.value })}>
      {Object.entries(roles).map(([key, role]) => <option value={key} key={key}>{role}</option>)}</select></label>
    <button disabled={busy}>Créer le compte</button>
  </form><section className="panel"><h2>Comptes existants</h2><ul className="records">
    {users.map(user => <li key={user.id}><strong>{user.username}</strong><span className="status">{roles[user.role]}</span></li>)}
  </ul></section></>;
}

function Benchmark({ results, busy, onRun }) {
  return <section className="panel"><div className="section-heading"><h2>Ollama et Groq</h2>
    <button disabled={busy} onClick={onRun}>Lancer la comparaison</button></div>
    <p>Trois décisions fictives identiques sont soumises à chaque modèle. La qualité mesure le recouvrement entre les critères attendus et les critères détectés.</p>
    {results?.map(result => <div key={result.provider}><h3>{result.provider}</h3>
      <div className="table-scroll"><table><thead><tr><th>Décision</th><th>État</th><th>Latence</th><th>JSON valide</th><th>Qualité</th><th>Tokens cloud (E/S)</th><th>RAM estimée</th><th>Coût estimé</th></tr></thead>
        <tbody>{result.runs.map((row, index) => <tr key={index}><td>{row.decision}</td><td>{row.status}</td>
          <td>{row.latency_ms == null ? '—' : row.latency_ms + ' ms'}</td>
          <td>{row.json_valid ? 'Oui' : row.status === 'mode démo' || row.status.includes('absente') ? '—' : 'Non'}</td>
          <td>{row.quality == null ? '—' : row.quality + ' %'}</td>
          <td>{row.prompt_tokens ?? '—'} / {row.completion_tokens ?? '—'}</td>
          <td>{row.model_ram_estimate_bytes == null ? '—' : Math.round(row.model_ram_estimate_bytes / 1048576) + ' Mio'}</td>
          <td>{row.estimated_usd == null ? '—' : row.estimated_usd.toFixed(7) + ' USD'}</td></tr>)}</tbody></table></div>
    </div>)}
  </section>;
}

function App() {
  const [user, setUser] = useState(() => JSON.parse(sessionStorage.getItem('cybertabletop') || 'null'));
  const [mode, setMode] = useState(null);
  const [page, setPage] = useState('Tableau de bord');
  const [history, setHistory] = useState([]);
  const [statistics, setStatistics] = useState([]);
  const [exercise, setExercise] = useState(null);
  const [accounts, setAccounts] = useState([]);
  const [benchmark, setBenchmark] = useState(null);
  const request = useRequest();

  function authenticate(account) {
    if (account) sessionStorage.setItem('cybertabletop', JSON.stringify(account));
    else sessionStorage.removeItem('cybertabletop');
    setUser(account); setPage('Tableau de bord'); setExercise(null);
    setHistory([]); setStatistics([]); setAccounts([]); setBenchmark(null);
  }

  async function refresh() {
    try {
      const [list, stats] = await Promise.all([api.get('/simulations'), api.get('/stats')]);
      setHistory(list.data); setStatistics(stats.data);
    } catch (error) {
      if (error.response?.status === 401) authenticate(null);
      else throw error;
    }
  }

  useEffect(() => { api.get('/health').then(res => setMode(res.data)).catch(() => {}); }, []);
  useEffect(() => { if (user) request.run(refresh); }, [user]);

  if (!user) return <Login onLogin={authenticate} mode={mode} />;
  const tabs = ['Tableau de bord', ...(user.role === 'participant' ? ['Nouvel exercice'] : ['Comparaison LLM']),
    ...(user.role === 'admin' ? ['Utilisateurs'] : [])];
  function navigate(tab) {
    setPage(tab);
    if (tab === 'Tableau de bord') request.run(refresh);
    if (tab === 'Utilisateurs') request.run(async () => setAccounts((await api.get('/users')).data));
  }
  function open() { setPage('Simulation'); }
  return <div className="workspace">
    <aside>
      <div className="brand"><span className="brand-mark">CT</span><span>CyberTabletop <b>AI</b></span></div>
      <nav aria-label="Navigation principale">{tabs.map(tab =>
        <button key={tab} aria-current={page === tab ? 'page' : undefined} onClick={() => navigate(tab)}>{tab}</button>)}</nav>
      <div className="profile"><strong>{user.username}</strong><small>{roles[user.role]}</small>
        <button className="secondary" onClick={() => authenticate(null)}>Déconnexion</button></div>
    </aside>
    <main>
      <header><div><p className="eyebrow">RÉPONSE AUX INCIDENTS</p><h1>{page}</h1></div>
        {mode && <span className="status">{mode.mode === 'demo' ? 'Démo déterministe · sans IA' : mode.mode === 'auto' ? 'Routage automatique' : mode.mode === 'groq' ? 'GroqCloud' : 'Ollama local'}</span>}
      </header>
      {request.error && <p role="alert" className="error">{request.error}</p>}
      {request.busy && <p role="status" className="muted">Traitement en cours…</p>}
      {page === 'Tableau de bord' && <Dashboard history={history} statistics={statistics}
        onOpen={id => request.run(async () => { setExercise((await api.get('/simulations/' + id)).data); open(); })} />}
      {page === 'Nouvel exercice' && <NewExercise busy={request.busy}
        onStart={form => request.run(async () => { setExercise((await api.post('/simulations', form)).data); open(); })} />}
      {page === 'Simulation' && exercise && <Exercise data={exercise} busy={request.busy} mode={mode}
        onDecision={form => request.run(async () => setExercise((await api.post('/simulations/' + exercise.id + '/decision', form)).data))}
        onPdf={() => request.run(async () => {
          const response = await api.get('/simulations/' + exercise.id + '/report.pdf', { responseType: 'blob' });
          const url = URL.createObjectURL(response.data);
          const link = document.createElement('a');
          link.href = url; link.download = 'CyberTabletop-Rapport.pdf'; link.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        })} />}
      {page === 'Utilisateurs' && <Accounts users={accounts} busy={request.busy}
        create={(form, clear) => request.run(async () => {
          await api.post('/users', form); clear(); setAccounts((await api.get('/users')).data);
        })} />}
      {page === 'Comparaison LLM' && <Benchmark results={benchmark} busy={request.busy}
        onRun={() => request.run(async () => setBenchmark((await api.post('/benchmark')).data))} />}
      <footer>CyberTabletop AI · Khadija Zaafa et Israa</footer>
    </main>
  </div>;
}

createRoot(document.getElementById('root')).render(<App />);
