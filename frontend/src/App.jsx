import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity, ArrowDownRight, ArrowRight, ArrowUpRight, BarChart3, Bell, CalendarDays, Check,
  CheckCircle2, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, Clock3, CloudUpload,
  Command, Compass, Download, ExternalLink, FileVideo2, Filter, Hash, Home, Instagram,
  Layers3, ListFilter, LoaderCircle, LogOut, MoreHorizontal, Play, Plus, Search, Settings2,
  ShieldCheck, Sparkles, Users2, X,
} from 'lucide-react'
import { api, PREVIEW_MODE } from './api'

const demoAccounts = [
  { id: 'demo-1', username: 'theminimalhome', full_name: 'The Minimal Home', niche: 'Home & living', followers_count: 28400, initials: 'MH', tone: 'sage' },
  { id: 'demo-2', username: 'wildtable.co', full_name: 'Wild Table', niche: 'Food & drink', followers_count: 18600, initials: 'WT', tone: 'peach' },
  { id: 'demo-3', username: 'slowdaysstudio', full_name: 'Slow Days Studio', niche: 'Lifestyle', followers_count: 52400, initials: 'SD', tone: 'lavender' },
  { id: 'demo-4', username: 'northandform', full_name: 'North & Form', niche: 'Design', followers_count: 32100, initials: 'NF', tone: 'blue' },
  { id: 'demo-5', username: 'goodgrain.daily', full_name: 'Good Grain Daily', niche: 'Food & drink', followers_count: 14700, initials: 'GG', tone: 'gold' },
  { id: 'demo-6', username: 'roomforplants', full_name: 'Room for Plants', niche: 'Home & living', followers_count: 41200, initials: 'RP', tone: 'green' },
  { id: 'demo-7', username: 'formandfield', full_name: 'Form & Field', niche: 'Design', followers_count: 22700, initials: 'FF', tone: 'rose' },
  { id: 'demo-8', username: 'dailyritualclub', full_name: 'Daily Ritual Club', niche: 'Lifestyle', followers_count: 63800, initials: 'DR', tone: 'mint' },
]

const demoCampaigns = [
  { id: 'c1', name: 'November — Sunday reset', caption: 'A slower start makes space for a better week. Save this for Sunday. #slowmorning #weekendritual', status: 'published', scheduled_at: 'Nov 30 · 9:00 AM', total: 8, published: 8 },
  { id: 'c2', name: 'Studio notes / 04', caption: 'Small details, considered carefully. A look inside the studio this week. #studiolife #designprocess', status: 'scheduled', scheduled_at: 'Dec 08 · 11:30 AM', total: 6, published: 0 },
  { id: 'c3', name: 'Winter table edit', caption: 'A table set for lingering. #tablescape #seasonalstyle', status: 'draft', scheduled_at: 'Not scheduled', total: 0, published: 0 },
]

const navGroups = [
  { label: 'Workspace', items: [{ id: 'overview', title: 'Overview', icon: Home }, { id: 'accounts', title: 'Accounts', icon: Users2 }, { id: 'publish', title: 'Publishing desk', icon: Layers3 }] },
  { label: 'Manage', items: [{ id: 'campaigns', title: 'Campaigns', icon: CalendarDays }, { id: 'analytics', title: 'Analytics', icon: BarChart3 }] },
]

const number = (value) => new Intl.NumberFormat('en', { notation: value > 9999 ? 'compact' : 'standard', maximumFractionDigits: 1 }).format(value || 0)
const shortDate = (date) => date ? new Date(date).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : 'Not scheduled'

function Avatar({ account, size = 'md' }) {
  const classes = `avatar avatar-${account.tone || 'sage'} avatar-${size}`
  return account.profile_picture_url
    ? <img className={classes} src={account.profile_picture_url} alt={`${account.username} profile`} />
    : <span className={`${classes} avatar-initials`}>{account.initials || account.username?.slice(0, 2).toUpperCase()}</span>
}

function Login({ onLogin, loading, error }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  return <main className="login-wrap"><div className="login-card"><Brand /><div className="login-copy"><p className="eyebrow">YOUR PUBLISHING WORKSPACE</p><h1>Everything in one place.</h1><p>Sign in to manage your connected professional accounts and publishing queue.</p></div><form onSubmit={(e) => { e.preventDefault(); onLogin(username, password) }} className="login-form"><label>Username<input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required /></label><label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>{error && <p className="form-error">{error}</p>}<button className="button button-dark full-button" disabled={loading}>{loading ? <LoaderCircle size={16} className="spin" /> : null} Sign in to workspace <ArrowRight size={16} /></button></form><div className="login-foot"><ShieldCheck size={15} /> Instagram access is handled securely through Meta OAuth.</div></div></main>
}

function Brand() { return <div className="brand"><span className="brand-mark"><Command size={17} strokeWidth={2.4} /></span><span>massmedia<span className="brand-light">.manager</span></span></div> }

function Sidebar({ page, setPage, onConnect, onLogout, live, accountCount }) {
  return <aside className="sidebar"><div className="sidebar-top"><Brand /><button className="workspace-switch"><span className="workspace-glyph">M</span><span><strong>Maison Studio</strong><small>Workspace</small></span><ChevronDown size={14} /></button></div><nav className="side-nav">{navGroups.map((group) => <div key={group.label} className="nav-group"><p>{group.label}</p>{group.items.map(({ id, title, icon: Icon }) => <button key={id} className={`nav-link ${page === id ? 'active' : ''}`} onClick={() => setPage(id)}><Icon size={17} strokeWidth={1.9} /><span>{title}</span>{id === 'accounts' && <span className="nav-count">{accountCount}</span>}</button>)}</div>)}</nav><div className="sidebar-bottom"><div className="capacity-card"><div className="capacity-head"><span>Account capacity</span><span>1,000</span></div><div className="capacity-track"><span style={{ width: `${Math.min(100, accountCount / 10)}%` }} /></div><small>{accountCount} of 1,000 connected</small><button onClick={onConnect}><Plus size={14} /> Add an account</button></div><button className="nav-link sidebar-settings" onClick={() => setPage('settings')}><Settings2 size={17} /><span>Settings</span></button><div className="profile-strip"><span className="profile-avatar">JM</span><span className="profile-info"><strong>Jordan Miller</strong><small>{live ? 'Workspace admin' : 'Preview workspace'}</small></span><button aria-label="Sign out" title="Sign out" onClick={onLogout}><LogOut size={16} /></button></div></div></aside>
}

function Header({ title, subtitle, onConnect, preview }) {
  return <header className="topbar"><div className="breadcrumb"><span>Maison Studio</span><ChevronRight size={13} /><strong>{title}</strong></div><div className="topbar-actions">{preview && <span className="preview-pill"><span /> Preview data</span>}<button className="icon-button notification-button" title="Notifications"><Bell size={17} /><i /></button><span className="topbar-divider" /><button className="button button-dark button-sm" onClick={onConnect}><Plus size={15} /> Connect account</button></div></header>
}

function PageTitle({ eyebrow, title, description, action }) { return <div className="page-title"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p className="title-description">{description}</p></div>{action}</div> }

function StatCard({ icon: Icon, label, value, change, trend = 'up', tint = 'mint', foot }) {
  const TrendIcon = trend === 'down' ? ArrowDownRight : ArrowUpRight
  return <article className="stat-card"><div className="stat-top"><span className={`stat-icon ${tint}`}><Icon size={17} /></span>{change && <span className={`stat-change ${trend}`}><TrendIcon size={13} /> {change}</span>}</div><p className="stat-label">{label}</p><div className="stat-value">{value}</div><p className="stat-foot">{foot}</p></article>
}

function Sparkline({ color = '#3a7663', fill = '#eaf3ee', points = '0,48 25,42 50,45 75,30 100,35 125,20 150,27 175,12 200,16 225,4' }) {
  return <svg viewBox="0 0 230 58" preserveAspectRatio="none" className="sparkline"><path d={`M${points} L225,58 L0,58Z`} fill={fill} /><polyline points={points} fill="none" stroke={color} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" /></svg>
}

function Overview({ accounts, campaigns, analytics, preview, setPage, onConnect, onCreateCampaign }) {
  const published = preview ? 126 : analytics?.successful_publications ?? 0
  const views = preview ? '1.28M' : analytics?.views == null ? '—' : number(analytics.views)
  const reach = preview ? '842K' : analytics?.reach == null ? '—' : number(analytics.reach)
  const upcoming = (campaigns || []).filter(c => c.status === 'scheduled').sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at))
  const dateLabel = new Intl.DateTimeFormat('en', { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date()).toUpperCase()
  return <>
    <PageTitle eyebrow={dateLabel} title="Good morning, Jordan" description="Here's what's happening across your Instagram network." action={<button className="button button-outline" onClick={onCreateCampaign}><CloudUpload size={16} /> Create a campaign</button>} />
    {preview && <div className="preview-banner"><div className="banner-icon"><Sparkles size={17} /></div><div><strong>You’re exploring the preview workspace</strong><p>Sample profiles and metrics are shown here. Connect Meta to load your real accounts and publish.</p></div><button onClick={onConnect}>Connect Meta <ArrowRight size={14} /></button></div>}
    <section className="stats-grid"><StatCard icon={Users2} label="Connected accounts" value={preview ? accounts.length : number(analytics?.connected_accounts)} change={preview ? '+2 this month' : undefined} foot="Professional profiles" /><StatCard icon={CheckCircle2} label="Published this month" value={published} change={preview ? '+18.6%' : undefined} foot="Across all accounts" tint="lavender" /><StatCard icon={Play} label="Total Reel views" value={views} change={preview ? '+12.4%' : undefined} foot="Views from published Reels" tint="peach" /><StatCard icon={Compass} label="Accounts reached" value={reach} change={preview ? '+8.2%' : undefined} foot="Unique accounts, where available" tint="blue" /></section>
    <section className="overview-grid">
      <article className="panel performance-panel">
        <div className="panel-heading"><div><p className="eyebrow">PERFORMANCE</p><h2>Publishing activity</h2></div><button className="select-button">Last 30 days <ChevronDown size={14} /></button></div>
        {preview ? <><div className="chart-legend"><span><i className="legend-dot green-dot" />Published Reels</span><span><i className="legend-dot sand-dot" />Views</span></div><div className="chart-area"><div className="chart-y"><span>4k</span><span>3k</span><span>2k</span><span>1k</span><span>0</span></div><div className="chart-main"><div className="chart-grid-lines"><i /><i /><i /><i /><i /></div><svg className="main-chart" viewBox="0 0 680 188" preserveAspectRatio="none" aria-label="Sample publishing activity chart"><defs><linearGradient id="areaGreen" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#529177" stopOpacity=".18" /><stop offset="1" stopColor="#529177" stopOpacity="0" /></linearGradient></defs><path d="M0 154 C22 145, 37 151, 58 133 S96 140, 118 120 S155 128, 177 104 S214 117, 236 95 S273 108, 295 82 S332 95, 354 68 S390 87, 413 78 S450 84, 472 55 S510 68, 531 47 S568 61, 590 34 S627 45, 649 21 S670 27, 680 18 L680 188 L0 188Z" fill="url(#areaGreen)" /><path d="M0 154 C22 145, 37 151, 58 133 S96 140, 118 120 S155 128, 177 104 S214 117, 236 95 S273 108, 295 82 S332 95, 354 68 S390 87, 413 78 S450 84, 472 55 S510 68, 531 47 S568 61, 590 34 S627 45, 649 21 S670 27, 680 18" fill="none" stroke="#4e8a72" strokeWidth="3" strokeLinecap="round" /><path d="M0 171 C35 168, 43 157, 74 164 S123 148, 148 157 S192 143, 222 151 S277 132, 302 141 S350 121, 385 135 S433 124, 459 132 S497 111, 530 124 S571 104, 600 117 S641 94, 680 101" fill="none" stroke="#d1b685" strokeWidth="2.4" strokeLinecap="round" strokeDasharray="5 6" /></svg><div className="chart-x"><span>Nov 07</span><span>Nov 12</span><span>Nov 17</span><span>Nov 22</span><span>Nov 27</span><span>Dec 06</span></div></div></div></> : <div className="chart-empty"><Activity size={19} /><strong>{analytics?.insights_available ? 'Your insight history is building' : 'No authorised Insights data yet'}</strong><span>{analytics?.insights_available ? 'Trend lines appear after more daily snapshots are collected.' : 'Publishing activity is recorded; views and reach appear when Meta returns authorised Insights.'}</span></div>}
        <div className="chart-summary"><div><span>Published</span><strong>{preview ? '126' : published}</strong></div><div><span>Avg. per day</span><strong>{preview ? '4.2' : number(analytics?.daily_average || 0)}</strong></div><div><span>Best performing</span><strong className="summary-best">{preview ? '@dailyritualclub' : analytics?.top_accounts?.[0]?.username ? `@${analytics.top_accounts[0].username}` : '—'} {preview && <ArrowUpRight size={14} />}</strong></div></div>
      </article>
      <article className="panel queue-panel"><div className="panel-heading"><div><p className="eyebrow">PUBLISHING QUEUE</p><h2>Coming up</h2></div><button className="text-link" onClick={() => setPage('queue')}>View queue <ArrowRight size={14} /></button></div>
        {preview ? <><div className="queue-date"><CalendarDays size={15} /><span>MONDAY, DECEMBER 8</span><span className="date-count">2 campaigns</span></div><div className="queue-card"><div className="queue-time"><strong>9:30</strong><small>AM</small></div><div className="queue-thumb thumb-sage"><span>MM</span><i><Play size={9} fill="currentColor" /></i></div><div className="queue-copy"><strong>Sunday reset — part II</strong><span>6 accounts · Lifestyle</span></div><span className="queue-state scheduled-state">Scheduled</span></div><div className="queue-card"><div className="queue-time"><strong>12:15</strong><small>PM</small></div><div className="queue-thumb thumb-peach"><span>WT</span><i><Play size={9} fill="currentColor" /></i></div><div className="queue-copy"><strong>A table worth slowing down for</strong><span>4 accounts · Food & drink</span></div><span className="queue-state scheduled-state">Scheduled</span></div><div className="queue-footer"><span className="sync-dot" /> Example schedule <span>·</span> Preview data</div></> : upcoming.length ? <><div className="queue-date"><CalendarDays size={15} /><span>{new Intl.DateTimeFormat('en', { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date(upcoming[0].scheduled_at)).toUpperCase()}</span><span className="date-count">{upcoming.length} campaign{upcoming.length === 1 ? '' : 's'}</span></div>{upcoming.slice(0, 3).map((campaign, index) => <div className="queue-card" key={campaign.id}><div className="queue-time"><strong>{new Intl.DateTimeFormat('en', { hour: 'numeric', minute: '2-digit' }).format(new Date(campaign.scheduled_at))}</strong></div><div className={`queue-thumb ${index % 2 ? 'thumb-peach' : 'thumb-sage'}`}><span>{campaign.name.slice(0, 2).toUpperCase()}</span><i><Play size={9} fill="currentColor" /></i></div><div className="queue-copy"><strong>{campaign.name}</strong><span>{campaign.account_count} accounts</span></div><span className="queue-state scheduled-state">Scheduled</span></div>)}<div className="queue-footer"><span className="sync-dot" /> Schedule loaded from workspace</div></> : <div className="queue-empty"><CalendarDays size={20} /><strong>Nothing scheduled yet</strong><span>Plan a campaign to see it here.</span><button className="text-link" onClick={() => setPage('publish')}>Create a campaign <ArrowRight size={13} /></button></div>}
      </article>
    </section>
    <section className="panel accounts-panel"><div className="panel-heading"><div><p className="eyebrow">YOUR NETWORK</p><h2>Connected accounts <span className="heading-count">{accounts.length}</span></h2></div><div className="panel-heading-actions"><button className="icon-button" onClick={() => setPage('accounts')} title="Search accounts"><Search size={17} /></button><button className="text-link" onClick={() => setPage('accounts')}>View all accounts <ArrowRight size={14} /></button></div></div><div className="account-preview-grid">{accounts.slice(0, 4).map((account) => <AccountMini key={account.id} account={account} />)}<button className="add-account-tile" onClick={onConnect}><span><Plus size={17} /></span><strong>Add account</strong><small>Connect an Instagram profile</small></button></div></section>
  </>
}
function AccountMini({ account }) { return <div className="account-mini"><Avatar account={account} /><div className="account-mini-copy"><strong>@{account.username}</strong><span>{account.niche || 'Professional account'}</span></div><div className="mini-followers"><strong>{number(account.followers_count)}</strong><span>followers</span></div><span className="live-check"><Check size={12} /></span></div> }

function AccountsPage({ accounts, preview, onConnect, onPublishSelected, onNicheChange, onDisconnect }) {
  const [query, setQuery] = useState('')
  const [niche, setNiche] = useState('All niches')
  const [selected, setSelected] = useState(new Set())
  const [currentPage, setCurrentPage] = useState(1)
  const pageSize = 50
  const niches = ['All niches', 'Unassigned', ...new Set(accounts.map(a => a.niche).filter(Boolean))]
  const nicheOptions = [...new Set(['Home & living', 'Food & drink', 'Lifestyle', 'Design', 'Beauty', 'Fitness', 'Travel', 'Fashion', ...accounts.map(a => a.niche).filter(Boolean)])]
  const filtered = accounts.filter(account => [account.username, account.full_name, account.niche].filter(Boolean).join(' ').toLowerCase().includes(query.toLowerCase()) && (niche === 'All niches' || (niche === 'Unassigned' ? !account.niche : account.niche === niche)))
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize))
  const visibleAccounts = filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize)
  const selectableVisible = visibleAccounts.filter(account => preview || account.status === 'connected')
  const totalFollowers = accounts.reduce((sum, account) => sum + (account.followers_count || 0), 0)
  const allVisibleSelected = selectableVisible.length > 0 && selectableVisible.every(account => selected.has(account.id))
  useEffect(() => setCurrentPage(1), [query, niche])
  const toggleVisible = () => setSelected(current => allVisibleSelected ? new Set([...current].filter(id => !selectableVisible.some(account => account.id === id))) : new Set([...current, ...selectableVisible.map(account => account.id)]))
  const updateNiche = (account, value) => onNicheChange(account, value || null)
  return <>
    <PageTitle eyebrow="ACCOUNT DIRECTORY" title="Your accounts" description="Manage the Instagram profiles connected to your workspace." action={<button className="button button-dark" onClick={onConnect}><Plus size={16} /> Connect account</button>} />
    {!preview && !accounts.length && <div className="inline-warning"><ShieldCheck size={16} /><span><strong>No Instagram accounts are connected yet.</strong> Configure your Meta app in the project .env, restart MassMedia Manager, then use Connect account to sign in through Instagram.</span></div>}
    <div className="account-summary-strip"><div><span>Connected profiles</span><strong>{accounts.length}</strong></div><div><span>Combined audience</span><strong>{number(totalFollowers)}</strong></div><div><span>Account capacity</span><strong>{accounts.length} <small>/ 1,000</small></strong></div><div className="summary-strip-status"><i /> {preview ? 'Preview data' : accounts.filter(account => account.status === 'connected').length + ' active'}</div></div>
    <div className="panel directory-panel">
      <div className="directory-toolbar"><div className="search-field"><Search size={16} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search accounts or niches" /><kbd>⌘ K</kbd></div><label className="filter-select"><Filter size={15} /><select value={niche} onChange={event => setNiche(event.target.value)}>{niches.map(item => <option key={item}>{item}</option>)}</select><ChevronDown size={14} /></label><span className="toolbar-result">{filtered.length} profiles</span>{selected.size > 0 && <button className="button button-dark button-sm" onClick={() => onPublishSelected([...selected].filter(id => accounts.some(account => account.id === id && (preview || account.status === 'connected'))))}>Use {selected.size} selected <ArrowRight size={13} /></button>}</div>
      <div className="table-wrap"><table className="accounts-table"><thead><tr><th><input type="checkbox" checked={allVisibleSelected} onChange={toggleVisible} aria-label="Select accounts on this page" /></th><th>ACCOUNT</th><th>NICHE</th><th>FOLLOWERS</th><th>STATUS</th><th>ACTIONS</th></tr></thead><tbody>
        {visibleAccounts.map(account => <tr key={account.id}><td><input type="checkbox" checked={selected.has(account.id)} disabled={!preview && account.status !== 'connected'} onChange={() => setSelected(current => { const next = new Set(current); next.has(account.id) ? next.delete(account.id) : next.add(account.id); return next })} aria-label={'Select ' + account.username} /></td><td><div className="table-account"><Avatar account={account} /><span><strong>@{account.username}</strong><small>{account.full_name || account.account_type}</small></span></div></td><td><select className="niche-edit" value={account.niche || ''} onChange={event => updateNiche(account, event.target.value)} aria-label={'Set niche for ' + account.username}><option value="">Assign niche…</option>{nicheOptions.map(item => <option key={item}>{item}</option>)}</select></td><td className="followers-cell">{account.followers_count == null ? '—' : number(account.followers_count)}</td><td>{preview ? <span className="status-good"><i /> Preview</span> : account.status === 'connected' ? <span className="status-good"><i /> Connected</span> : <button className="reconnect-button" onClick={onConnect}>Reconnect</button>}</td><td><button className="account-disconnect" onClick={async () => { if (await onDisconnect(account)) setSelected(current => { const next = new Set(current); next.delete(account.id); return next }) }}>Disconnect</button></td></tr>)}
      </tbody></table></div>
      {!filtered.length && <div className="empty-filter"><Search size={20} /><strong>{accounts.length ? 'No matching accounts' : 'No accounts connected'}</strong><span>{accounts.length ? 'Try a different search or niche.' : 'Connect a Professional account through Meta OAuth to see it here.'}</span></div>}
      <div className="table-footer"><span>Showing <strong>{filtered.length ? (currentPage - 1) * pageSize + 1 : 0}–{Math.min(currentPage * pageSize, filtered.length)}</strong> of <strong>{filtered.length}</strong> matching accounts</span><div><button className="page-control" disabled={currentPage <= 1} onClick={() => setCurrentPage(page => Math.max(1, page - 1))} aria-label="Previous page"><ChevronLeft size={15} /></button><span className="page-number">{currentPage} / {pageCount}</span><button className="page-control" disabled={currentPage >= pageCount} onClick={() => setCurrentPage(page => Math.min(pageCount, page + 1))} aria-label="Next page"><ChevronRight size={15} /></button></div></div>
    </div>
    {preview && <p className="page-note"><Sparkles size={14} /> These example profiles are preview data. Your real accounts will appear after Instagram OAuth is connected.</p>}
  </>
}
function UploadZone({ label, accept, file, onFile, hint, icon = CloudUpload }) {
  const Icon = icon
  return <label className={`upload-zone ${file ? 'has-file' : ''}`}><input type="file" accept={accept} onChange={e => onFile(e.target.files?.[0] || null)} />{file ? <><span className="upload-icon uploaded"><Check size={17} /></span><span className="upload-copy"><strong>{file.name}</strong><small>{file.existingAssetId ? 'Previously uploaded · Ready to reuse' : `${(file.size / 1024 / 1024).toFixed(1)} MB · Ready to upload`}</small></span><button type="button" className="remove-file" onClick={(e) => { e.preventDefault(); onFile(null) }} aria-label="Remove file"><X size={16} /></button></> : <><span className="upload-icon"><Icon size={18} /></span><span className="upload-copy"><strong>{label}</strong><small>{hint}</small></span><span className="browse-button">Browse files</span></>}</label>
}

function PublishPage({ accounts, preview, systemStatus, onCampaignCreated, initialSelectedIds = [], initialCampaign = null }) {
  const [reuseTemplate, setReuseTemplate] = useState(initialCampaign)
  const [campaignName, setCampaignName] = useState(initialCampaign ? `${initialCampaign.name} (copy)` : 'Untitled campaign')
  const [caption, setCaption] = useState(initialCampaign?.caption || '')
  const [video, setVideo] = useState(() => initialCampaign?.video_asset_id ? { name: initialCampaign.video_filename || 'Previously uploaded Reel', size: 0, existingAssetId: initialCampaign.video_asset_id } : null)
  const [cover, setCover] = useState(() => initialCampaign?.cover_asset_id ? { name: initialCampaign.cover_filename || 'Previously uploaded cover', size: 0, existingAssetId: initialCampaign.cover_asset_id } : null)
  const [tagInput, setTagInput] = useState('')
  const [tags, setTags] = useState([])
  const [query, setQuery] = useState('')
  const [nicheFilter, setNicheFilter] = useState('All niches')
  const [selected, setSelected] = useState(() => { const ids = initialCampaign?.account_ids?.length ? initialCampaign.account_ids : initialSelectedIds.length ? initialSelectedIds : accounts.slice(0, 4).map(a => a.id); return new Set(ids.filter(id => accounts.some(a => a.id === id && (preview || a.status === 'connected')))) })
  const [schedule, setSchedule] = useState('now')
  const [scheduledAt, setScheduledAt] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [publishingAuthorized, setPublishingAuthorized] = useState(false)
  const niches = ['All niches', ...new Set(accounts.map(a => a.niche).filter(Boolean))]
  const filtered = accounts.filter(a => `${a.username} ${a.niche || ''}`.toLowerCase().includes(query.toLowerCase()) && (nicheFilter === 'All niches' || a.niche === nicheFilter))
  const eligibleAccounts = accounts.filter(a => preview || a.status === 'connected')
  const eligibleVisible = filtered.filter(a => preview || a.status === 'connected')
  const allVisibleSelected = eligibleVisible.length > 0 && eligibleVisible.every(a => selected.has(a.id))
  const allEligibleSelected = eligibleAccounts.length > 0 && eligibleAccounts.every(a => selected.has(a.id))
  const totalFollowers = accounts.filter(a => selected.has(a.id)).reduce((sum, a) => sum + (a.followers_count || 0), 0)
  const toggle = (id) => { setPublishingAuthorized(false); setSelected(current => { const next = new Set(current); next.has(id) ? next.delete(id) : next.add(id); return next }) }
  const toggleAll = () => { setPublishingAuthorized(false); setSelected(current => allEligibleSelected ? new Set() : new Set(eligibleAccounts.map(a => a.id))) }
  const toggleVisible = () => { setPublishingAuthorized(false); setSelected(current => allVisibleSelected ? new Set([...current].filter(id => !eligibleVisible.some(a => a.id === id))) : new Set([...current, ...eligibleVisible.map(a => a.id)])) }
  const addTags = (raw) => { const newTags = raw.split(/[\s,]+/).map(t => t.replace(/^#/, '')).filter(Boolean); if (newTags.length) setTags(current => [...new Set([...current, ...newTags])]); setTagInput('') }
  const upload = async (file, kind) => {
    if (!file || preview) return null
    setSaving(true); setError('')
    try { return await api.upload(file, kind) } catch (e) { setError(e.message); return null } finally { setSaving(false) }
  }
  const submit = async (asDraft = false) => {
    if (preview) { setError('Preview mode is view-only. Connect Meta and configure the API to publish.'); return }
    setError(''); setMessage('')
    if (!video) { setError('Add a Reel video before creating this campaign.'); return }
    if (!selected.size && !asDraft) { setError('Select at least one connected account.'); return }
    if (!asDraft && !publishingAuthorized) { setError('Confirm publishing authorization for every selected account.'); return }
    setBusy(true)
    try {
      const videoAsset = video.existingAssetId ? { id: video.existingAssetId } : await api.upload(video, 'video')
      const coverAsset = cover ? (cover.existingAssetId ? { id: cover.existingAssetId } : await api.upload(cover, 'cover')) : null
      const finalCaption = [caption.trim(), tags.map(tag => `#${tag}`).join(' ')].filter(Boolean).join('\n\n')
      if (!asDraft && schedule === 'later' && !scheduledAt) throw new Error('Choose a date and time for this scheduled campaign.')
      const result = await api.createCampaign({ name: campaignName, caption: finalCaption, video_asset_id: videoAsset.id, cover_asset_id: coverAsset?.id || null, account_ids: [...selected], scheduled_at: !asDraft && schedule === 'later' ? new Date(scheduledAt).toISOString() : null, save_as_draft: asDraft, publishing_authorized: !asDraft && publishingAuthorized })
      setMessage(asDraft ? 'Campaign saved as a draft.' : `Campaign created for ${selected.size} account${selected.size === 1 ? '' : 's'}.`)
      onCampaignCreated?.(result)
      setVideo(null); setCover(null); setReuseTemplate(null); setPublishingAuthorized(false)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  return <><PageTitle eyebrow="PUBLISHING DESK" title="Create a campaign" description="Prepare one Reel, then tailor its rollout across your connected accounts." action={<span className="draft-indicator"><i /> Draft not saved</span>} />
    {preview && <div className="inline-warning"><ShieldCheck size={16} /><span><strong>Preview mode is enabled.</strong> Set VITE_PREVIEW_MODE=false to use saved workspace data.</span></div>}
    {!preview && systemStatus?.local_uploads_configured && <div className="inline-warning"><ShieldCheck size={16} /><span><strong>Reel uploads and drafts are active on this computer.</strong> Live Instagram publishing still needs Meta OAuth credentials and public S3-compatible media storage.</span></div>}
    <div className="publish-layout"><div className="publish-main"><section className="panel composer-panel"><div className="section-heading"><span className="step-number">01</span><div><h2>Campaign details</h2><p>Name this campaign to find it in your history.</p></div></div><label className="field-label">Campaign name<input className="text-input" value={campaignName} onChange={e => setCampaignName(e.target.value)} placeholder="e.g. December studio edit" /></label><div className="form-divider" /><div className="section-heading section-gap"><span className="step-number">02</span><div><h2>Reel content</h2><p>Upload the video and write your caption.</p></div></div><label className="field-label">Reel video <span className="required">*</span></label><UploadZone label="Choose your Reel or browse" accept="video/mp4,video/quicktime,.mp4,.mov" file={video} onFile={(file) => { setVideo(file); setPublishingAuthorized(false); if (file) setReuseTemplate(current => current ? { ...current, video_asset_id: null } : current) }} hint="MP4 or MOV · up to 300 MB" icon={FileVideo2} /><label className="field-label caption-label">Caption</label><div className="caption-wrap"><textarea value={caption} onChange={e => setCaption(e.target.value)} placeholder="Write a caption that feels like you…" maxLength={2200} /><span>{caption.length} / 2,200</span></div><div className="hashtag-composer"><Hash size={15} /><input value={tagInput} onChange={e => setTagInput(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); addTags(tagInput) } }} onBlur={() => tagInput && addTags(tagInput)} placeholder="Add hashtags and press Enter" /><button type="button" onClick={() => addTags(tagInput)}>Add</button></div>{tags.length > 0 && <div className="tag-list">{tags.map(tag => <span key={tag}>#{tag}<button onClick={() => setTags(tags.filter(t => t !== tag))}><X size={12} /></button></span>)}</div>}<div className="cover-row"><div><strong>Cover image <span>Optional</span></strong><small>Choose a frame for your Reel cover.</small></div><UploadZone label="Add a cover" accept="image/jpeg,.jpg,.jpeg" file={cover} onFile={(file) => { setCover(file); if (file) setReuseTemplate(current => current ? { ...current, cover_asset_id: null } : current) }} hint="JPEG · up to 8 MB" icon={Plus} /></div><label className="schedule-toggle"><input type="checkbox" checked={schedule === 'later'} onChange={e => setSchedule(e.target.checked ? 'later' : 'now')} /><span className="toggle-track" /><span><strong>Schedule this campaign</strong><small>Choose a time to start publishing.</small></span></label>{schedule === 'later' && <label className="field-label schedule-field">Publish date and time<input className="text-input" type="datetime-local" value={scheduledAt} onChange={e => setScheduledAt(e.target.value)} required /></label>}</section>
      <section className="panel target-panel"><div className="section-heading"><span className="step-number">03</span><div><h2>Choose accounts</h2><p>Select where this Reel should be published. Saving a draft does not require connected accounts.</p></div></div><div className="target-toolbar"><div className="search-field compact-search"><Search size={15} /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search accounts or niche" /></div><label className="filter-select niche-filter"><Filter size={14} /><select value={nicheFilter} onChange={e => setNicheFilter(e.target.value)}>{niches.map(item => <option key={item}>{item}</option>)}</select><ChevronDown size={13} /></label><button className="select-all-button" onClick={toggleAll}>{allEligibleSelected ? 'Deselect all' : `Select all ${eligibleAccounts.length === 1000 ? '1,000' : eligibleAccounts.length}`} <ArrowRight size={14} /></button></div><div className="account-picker-list">{filtered.map(account => <button key={account.id} className={`picker-row ${selected.has(account.id) ? 'selected' : ''}`} disabled={!preview && account.status !== 'connected'} onClick={() => toggle(account.id)}><span className={`checkbox-visual ${selected.has(account.id) ? 'checked' : ''}`}>{selected.has(account.id) && <Check size={12} />}</span><Avatar account={account} size="sm" /><span className="picker-name"><strong>@{account.username}</strong><small>{account.status && account.status !== 'connected' && !preview ? 'Reconnect to publish' : account.niche || 'Professional account'}</small></span><span className="picker-followers">{number(account.followers_count)} <small>followers</small></span></button>)}</div><div className="account-picker-footer"><span>{selected.size} account{selected.size === 1 ? '' : 's'} selected</span><button onClick={toggleVisible}>{allVisibleSelected ? 'Clear visible' : 'Select visible'} <ChevronDown size={13} /></button></div></section>
      <label className="publish-confirmation"><input type="checkbox" checked={publishingAuthorized} onChange={event => setPublishingAuthorized(event.target.checked)} disabled={preview || busy || saving} /><span><strong>Confirm publishing authorization</strong><small>I have permission to publish this Reel from every selected account and rights to use the video. This creates one post per selected account.</small></span></label>
      {error && <div className="notice error-notice"><X size={16} /> {error}</div>}{message && <div className="notice success-notice"><CheckCircle2 size={16} /> {message}</div>}
      <div className="publish-actions"><button className="button button-outline" onClick={() => submit(true)} disabled={busy || saving}>Save draft</button><button className="button button-dark publish-button" onClick={() => submit(false)} disabled={preview || busy || saving || !systemStatus?.publishing_ready || !accounts.length || !publishingAuthorized}>{busy || saving ? <LoaderCircle className="spin" size={16} /> : <Instagram size={16} />} PUBLISH TO ALL <ArrowRight size={15} /></button></div>
    </div><aside className="publish-aside"><div className="panel audience-card"><div className="panel-heading"><div><p className="eyebrow">CAMPAIGN REACH</p><h2>Audience preview</h2></div><span className="live-check"><Check size={12} /></span></div><div className="audience-total">{number(totalFollowers)}<span> potential followers</span></div><div className="audience-avatars">{accounts.filter(a => selected.has(a.id)).slice(0, 5).map(a => <Avatar key={a.id} account={a} size="sm" />)}<span>+{Math.max(0, selected.size - 5)}</span></div><div className="audience-foot"><span>{selected.size} selected accounts</span><span>{accounts.filter(a => selected.has(a.id)).length ? `${new Set(accounts.filter(a => selected.has(a.id)).map(a => a.niche)).size} niches` : 'No accounts selected'}</span></div></div><div className="tip-card"><span><Sparkles size={16} /></span><strong>One Reel, every audience</strong><p>We’ll create a separate publishing job for each account and keep the same caption across your campaign.</p><button>Campaign guide <ArrowRight size={13} /></button></div><div className="meta-note"><ShieldCheck size={15} /><span>Publishing uses Meta’s official API. Account limits are checked before each post.</span></div></aside></div></>
}

function CampaignsPage({ campaigns, preview, setPage, onReuse, onNewCampaign }) {
  const [filter, setFilter] = useState('All campaigns')
  const filterStatus = { 'Scheduled': 'scheduled', 'Published': 'published', 'Drafts': 'draft' }
  const filtered = filter === 'All campaigns' ? campaigns : campaigns.filter(c => c.status === filterStatus[filter])
  return <><PageTitle eyebrow="CAMPAIGN LIBRARY" title="Campaigns" description="Your drafts, scheduled posts and publishing history." action={<button className="button button-dark" onClick={onNewCampaign}><Plus size={16} /> New campaign</button>} /><div className="campaign-controls"><div className="filter-tabs">{['All campaigns', 'Scheduled', 'Published', 'Drafts'].map((item) => <button key={item} className={filter === item ? 'active' : ''} onClick={() => setFilter(item)}>{item}</button>)}</div><span className="select-button">{filtered.length} campaigns</span></div><div className="campaign-grid">{filtered.map((campaign, index) => <article className="campaign-card" key={campaign.id}><div className={`campaign-art art-${index % 4}`}><span className="art-orbit orbit-one" /><span className="art-orbit orbit-two" /><span className="art-wordmark">{campaign.name.split(/[ —/]/)[0]}</span><span className="art-play"><Play size={15} fill="currentColor" /></span><span className={`campaign-status ${campaign.status}`}>{{ published: 'Published', scheduled: 'Scheduled', draft: 'Draft', queued: 'In queue', publishing: 'Publishing', partial: 'Partially published', failed: 'Needs attention' }[campaign.status] || 'In progress'}</span></div><div className="campaign-card-body"><div className="campaign-card-date"><Clock3 size={13} /> {campaign.scheduled_at === 'Not scheduled' ? 'Not scheduled' : campaign.scheduled_at?.includes('·') ? campaign.scheduled_at : shortDate(campaign.scheduled_at || campaign.created_at)}</div><h3>{campaign.name}</h3><p>{campaign.caption || 'No caption added yet.'}</p><div className="campaign-card-stats"><span><Users2 size={14} /> {campaign.total || campaign.account_count || 0} accounts</span><span>{campaign.status === 'published' ? <><CheckCircle2 size={14} /> {campaign.published || campaign.published_count || 0} published</> : campaign.status === 'scheduled' ? <><CalendarDays size={14} /> Scheduled</> : campaign.status === 'draft' ? <><FileVideo2 size={14} /> Draft</> : <><Activity size={14} /> {campaign.published_count || 0} published</>}</span></div><button className="campaign-open" onClick={() => onReuse(campaign)}>Reuse campaign <ArrowRight size={14} /></button></div></article>)}</div>{!filtered.length && <div className="empty-panel"><CalendarDays size={22} /><strong>No campaigns here yet</strong><span>Create a campaign to start building your publishing history.</span></div>}{preview && <p className="page-note"><Sparkles size={14} /> Campaigns shown are examples. Drafts and publishing history will load from your database after setup.</p>}</>
}

function AnalyticsPage({ preview, analytics, accounts, setPage }) {
  const topAccounts = preview ? accounts.slice(0, 5) : analytics?.top_accounts || []
  const breakdown = preview ? { likes: 68, comments: 14, saves: 11, shares: 7 } : analytics?.engagement_breakdown
  const mixTotal = breakdown ? (breakdown.likes || 0) + (breakdown.comments || 0) + (breakdown.saves || 0) + (breakdown.shares || 0) : 0
  const likePct = mixTotal ? Math.round((breakdown.likes || 0) / mixTotal * 100) : 0
  const commentPct = mixTotal ? Math.round((breakdown.comments || 0) / mixTotal * 100) : 0
  const savedPct = mixTotal ? 100 - likePct - commentPct : 0
  const donut = mixTotal ? `conic-gradient(#5e9778 0 ${likePct}%, #cd8666 ${likePct}% ${likePct + commentPct}%, #d4bb8c ${likePct + commentPct}% 100%)` : '#eef1ed'
  const metric = (name) => preview ? ({ views: '1.28M', reach: '842K', engagements: '96.4K', successful_publications: '126' })[name] : analytics?.[name] == null ? '—' : number(analytics[name])
  const exportReport = () => {
    const rows = [
      ['Metric', 'Value'],
      ['Connected accounts', analytics?.connected_accounts ?? ''],
      ['Successful publications (30 days)', analytics?.successful_publications ?? ''],
      ['Failed publications', analytics?.failed_publications ?? ''],
      ['Pending publications', analytics?.pending_publications ?? ''],
      ['Reel views', analytics?.views ?? ''],
      ['Reach', analytics?.reach ?? ''],
      ['Engagements', analytics?.engagements ?? ''],
      ['Last synced', analytics?.last_synced_at ?? ''],
      [],
      ['Account', 'Niche', 'Views', 'Reach', 'Engagements', 'Published'],
      ...topAccounts.map(account => [account.username, account.niche, account.views, account.reach, account.engagements, account.published]),
    ]
    const csv = rows.map(row => row.map(value => '"' + String(value ?? '').replaceAll('"', '""') + '"').join(',')).join('\r\n')
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'massmedia-analytics-' + new Date().toISOString().slice(0, 10) + '.csv'
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <><PageTitle eyebrow="PERFORMANCE OVERVIEW" title="Analytics" description="Understand how your campaigns are reaching each audience." action={<button className="button button-outline" onClick={exportReport} disabled={preview} title={preview ? "Preview metrics cannot be exported" : "Download live analytics as CSV"}><Download size={15} /> Export report</button>} /><div className="analytics-period"><span>Performance period</span><button className="select-button">Last 30 days <ChevronDown size={14} /></button></div><section className="stats-grid analytics-stats"><StatCard icon={Play} label="Reel views" value={metric('views')} change={preview ? '+12.4%' : undefined} foot="Views, where returned by Meta" tint="peach" /><StatCard icon={Compass} label="Accounts reached" value={metric('reach')} change={preview ? '+8.2%' : undefined} foot="Unique accounts reached" tint="blue" /><StatCard icon={Activity} label="Engagements" value={metric('engagements')} change={preview ? '+6.8%' : undefined} foot="Likes, comments, saves & shares" tint="lavender" /><StatCard icon={CheckCircle2} label="Successful publishes" value={metric('successful_publications')} foot="In this period" /></section><div className="analytics-grid"><section className="panel analytics-chart-panel"><div className="panel-heading"><div><p className="eyebrow">AUDIENCE GROWTH</p><h2>Views & reach</h2></div>{preview && <div className="chart-legend"><span><i className="legend-dot green-dot" />Views</span><span><i className="legend-dot sand-dot" />Reach</span></div>}</div>{preview ? <div className="analytics-chart"><Sparkline points="0,110 22,104 44,112 66,85 88,91 110,68 132,79 154,51 176,59 198,37 220,41" /><div className="chart-x"><span>Nov 07</span><span>Nov 14</span><span>Nov 21</span><span>Nov 28</span><span>Dec 06</span></div></div> : <div className="analytics-empty"><Activity size={19} /><strong>{analytics?.insights_available ? 'Daily trend history is building' : 'Authorised insights are not available yet'}</strong><span>Meta metrics appear here when the connected account and app permissions allow them.</span></div>}<p className="analytics-disclaimer"><ShieldCheck size={14} /> Data is provided by authorised Instagram Insights. Some metrics depend on account eligibility and Meta permissions.</p></section><section className="panel engagement-panel"><div className="panel-heading"><div><p className="eyebrow">ENGAGEMENT MIX</p><h2>Interactions</h2></div><MoreHorizontal size={18} /></div><div className="engagement-donut" style={{ background: donut }}><div><strong>{metric('engagements')}</strong><span>{mixTotal ? 'interactions' : 'no data yet'}</span></div></div><div className="engagement-legend"><span><i className="legend-dot green-dot" /> Likes <strong>{mixTotal ? `${likePct}%` : '—'}</strong></span><span><i className="legend-dot peach-dot" /> Comments <strong>{mixTotal ? `${commentPct}%` : '—'}</strong></span><span><i className="legend-dot sand-dot" /> Saves & shares <strong>{mixTotal ? `${savedPct}%` : '—'}</strong></span></div></section></div><section className="panel performance-table-panel"><div className="panel-heading"><div><p className="eyebrow">ACCOUNT PERFORMANCE</p><h2>Top accounts</h2></div><button className="text-link" onClick={() => setPage("accounts")}>View accounts <ArrowRight size={14} /></button></div><div className="table-wrap"><table className="accounts-table performance-table"><thead><tr><th>ACCOUNT</th><th>REEL VIEWS</th><th>REACH</th><th>ENGAGEMENT RATE</th><th>PUBLISHED</th></tr></thead><tbody>{topAccounts.map((a, i) => <tr key={a.id || a.username}><td><div className="table-account"><Avatar account={a} size="sm" /><span><strong>@{a.username}</strong><small>{a.niche || 'Instagram Professional'}</small></span></div></td><td>{preview ? ['186.2k', '152.8k', '143.4k', '118.7k', '97.2k'][i] : a.views == null ? '—' : number(a.views)}</td><td>{preview ? ['124.5k', '108.3k', '96.7k', '78.2k', '65.1k'][i] : a.reach == null ? '—' : number(a.reach)}</td><td>{preview ? ['8.4%', '7.9%', '7.2%', '6.8%', '6.4%'][i] : a.reach ? `${(a.engagements / a.reach * 100).toFixed(1)}%` : '—'}</td><td>{preview ? [24, 20, 19, 18, 15][i] : a.published}</td></tr>)}</tbody></table></div>{!topAccounts.length && <div className="empty-filter"><BarChart3 size={20} /><strong>No account performance to show</strong><span>Published content and authorised Insights will appear here.</span></div>}</section>{preview && <p className="page-note"><Sparkles size={14} /> Illustrative preview metrics. Live analytics only display values returned by Meta.</p>}</>
}
function QueuePage({ jobs, summary, preview, onRetryCampaign, onResolveJob }) {
  const counts = preview ? { published: 18, pending: 4, failed: 1 } : {
    published: summary?.published || 0,
    pending: (summary?.queued || 0) + (summary?.scheduled || 0) + (summary?.preparing || 0) + (summary?.publishing || 0),
    failed: (summary?.failed || 0) + (summary?.needs_review || 0) + (summary?.paused || 0),
  }
  const [reviewJob, setReviewJob] = useState(null)
  const [mediaId, setMediaId] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(false)
  const retry = async (campaignId) => { setBusy(true); setActionError(''); try { await onRetryCampaign(campaignId) } catch (e) { setActionError(e.message) } finally { setBusy(false) } }
  const resolve = async (published) => { setBusy(true); setActionError(''); try { await onResolveJob(reviewJob.id, { published, published_media_id: published ? mediaId.trim() : null }); setReviewJob(null); setMediaId('') } catch (e) { setActionError(e.message) } finally { setBusy(false) } }
  return <><PageTitle eyebrow="LIVE ACTIVITY" title="Publishing queue" description="Track each account's publishing job in real time." action={<span className="queue-live"><i /> {preview ? 'Preview' : 'Live updates'}</span>} /><div className="queue-summary-grid"><StatCard icon={CheckCircle2} label="Published" value={counts.published || 0} foot="Successfully live" /><StatCard icon={Clock3} label="Pending" value={counts.pending || 0} foot="Waiting or processing" tint="blue" /><StatCard icon={Activity} label="Failed / review" value={counts.failed || 0} foot="Requires attention" tint="peach" /></div>{reviewJob && <section className="panel review-panel"><div className="review-heading"><span className="setting-icon security-setting"><ShieldCheck size={18} /></span><div><h2>Confirm the Instagram outcome</h2><p>Meta did not confirm this publish request. Check the Instagram account before continuing.</p></div><button className="icon-button" onClick={() => { setReviewJob(null); setActionError('') }}><X size={16} /></button></div><div className="review-actions"><label className="field-label">If the Reel is live, enter its Instagram media ID<input className="text-input" value={mediaId} onChange={e => setMediaId(e.target.value)} placeholder="Instagram media ID" /></label><button className="button button-outline" disabled={busy} onClick={() => resolve(false)}>It did not publish — retry</button><button className="button button-dark" disabled={busy || !mediaId.trim()} onClick={() => resolve(true)}><Check size={14} /> Confirm published</button></div>{actionError && <p className="form-error">{actionError}</p>}</section>}<section className="panel queue-table-panel"><div className="panel-heading"><div><p className="eyebrow">ACCOUNT JOBS</p><h2>Recent activity</h2></div><span className="select-button">{jobs?.length || 0} jobs loaded</span></div><div className="table-wrap"><table className="accounts-table"><thead><tr><th>ACCOUNT</th><th>CAMPAIGN</th><th>STATUS</th><th>UPDATED</th><th>DETAILS</th></tr></thead><tbody>{(preview ? demoAccounts.slice(0, 6).map((a, i) => ({ id: a.id, account: a, campaign_name: i % 2 ? 'Studio notes / 04' : 'November — Sunday reset', status: i < 4 ? 'published' : i === 4 ? 'queued' : 'failed', updated_at: new Date().toISOString(), error_message: i === 5 ? 'Reconnect account to resume' : '' })) : jobs || []).map((job) => { const account = job.account || accountsFromJob(job); return <tr key={job.id}><td><div className="table-account">{account && <Avatar account={account} size="sm" />}<span><strong>@{account?.username || job.username || 'Instagram account'}</strong><small>{account?.niche || 'Professional account'}</small></span></div></td><td>{job.campaign_name || job.campaign || '—'}</td><td><QueueStatus status={job.status} /></td><td>{job.updated_at ? shortDate(job.updated_at) : '—'}</td><td className="job-detail">{job.error_message || job.published_media_id || '—'}{!preview && job.status === 'failed' && <button className="job-action" disabled={busy} onClick={() => retry(job.campaign_id)}>Retry</button>}{!preview && job.status === 'needs_review' && <button className="job-action" onClick={() => { setReviewJob(job); setMediaId(''); setActionError('') }}>Review</button>}</td></tr> })}</tbody></table></div>{!preview && !jobs?.length && <div className="empty-filter"><Layers3 size={20} /><strong>Your queue is clear</strong><span>Campaign jobs will appear here as soon as they’re created.</span></div>}</section><p className="page-note"><ShieldCheck size={14} /> Each account is processed independently. Review-needed jobs are not retried until you confirm whether Instagram published them.</p></>
}
function accountsFromJob(job) { return job.instagram_account || job.account_data || null }
function QueueStatus({ status }) { const label = ({ published: 'Published', queued: 'Pending', scheduled: 'Scheduled', preparing: 'Preparing', publishing: 'Publishing', failed: 'Failed', needs_review: 'Review needed', paused: 'Paused' })[status] || status; return <span className={`queue-status ${status}`}><i />{label}</span> }

function SettingsPage({ preview, onConnect, live, systemStatus }) { return <><PageTitle eyebrow="WORKSPACE PREFERENCES" title="Settings" description="Review your connected services and workspace setup." /><div className="settings-grid"><section className="panel setting-card"><div className="setting-icon instagram-setting"><Instagram size={19} /></div><div className="setting-content"><h2>Instagram connection</h2><p>{systemStatus?.meta_configured ? 'Meta OAuth is configured. Connect an eligible Instagram Professional account.' : 'Add META_APP_ID, META_APP_SECRET, and META_REDIRECT_URI to the Desktop project .env, then restart the app.'}</p><span className={`connection-state ${systemStatus?.meta_configured ? 'connected' : ''}`}><i />{systemStatus?.meta_configured ? 'Meta app configured' : 'Meta setup required'}</span></div><button className="button button-outline button-sm" onClick={onConnect}>Connect account</button></section><section className="panel setting-card"><div className="setting-icon security-setting"><ShieldCheck size={19} /></div><div className="setting-content"><h2>Token security</h2><p>Instagram access tokens are encrypted at rest and never sent to the browser.</p><span className={`connection-state ${systemStatus?.token_encryption_configured ? 'connected' : ''}`}><i />{systemStatus?.token_encryption_configured ? 'Encrypted storage ready' : 'Encryption key required'}</span></div><button className="icon-button"><ArrowRight size={16} /></button></section><section className="panel setting-card"><div className="setting-icon queue-setting"><Activity size={19} /></div><div className="setting-content"><h2>Publishing infrastructure</h2><p>{systemStatus?.storage_configured ? 'Public S3-compatible media storage is configured.' : 'To publish, configure S3_BUCKET, AWS credentials, and S3_PUBLIC_ENDPOINT_URL in .env. Local uploads remain available for drafts.'}</p><span className={`connection-state ${systemStatus?.publishing_ready ? 'connected' : ''}`}><i />{systemStatus?.publishing_ready ? 'Ready for live publishing' : 'Draft mode ready'}</span></div><button className="icon-button"><ArrowRight size={16} /></button></section></div>{preview && <p className="page-note"><Sparkles size={14} /> Preview mode is enabled. Set VITE_PREVIEW_MODE=false to use the connected backend.</p>}</> }

export default function App() {
  const [page, setPage] = useState('overview')
  const [accounts, setAccounts] = useState(PREVIEW_MODE ? demoAccounts : [])
  const [campaigns, setCampaigns] = useState(PREVIEW_MODE ? demoCampaigns : [])
  const [analytics, setAnalytics] = useState(null)
  const [jobs, setJobs] = useState([])
  const [queueSummary, setQueueSummary] = useState({})
  const [systemStatus, setSystemStatus] = useState(null)
  const [authenticated, setAuthenticated] = useState(PREVIEW_MODE)
  const [loginError, setLoginError] = useState('')
  const [loginBusy, setLoginBusy] = useState(false)
  const [live, setLive] = useState(false)
  const [toast, setToast] = useState('')
  const [mobileNav, setMobileNav] = useState(false)
  const [campaignTargets, setCampaignTargets] = useState([])
  const [campaignTemplate, setCampaignTemplate] = useState(null)
  const notify = useCallback((text) => { setToast(text); window.setTimeout(() => setToast(''), 4000) }, [])
  const loadData = useCallback(async () => {
    try {
      const [accountList, campaignList, queue, insights, health] = await Promise.all([api.accounts(), api.campaigns(), api.queue(), api.analytics(), api.health()])
      setAccounts(accountList.items || accountList); setCampaigns(campaignList.items || campaignList); setJobs(queue.items || queue); setQueueSummary(queue.statuses || {}); setAnalytics(insights); setSystemStatus(health); setLive(true)
    } catch (e) { setLive(false); if (e.status === 401) setAuthenticated(false) }
  }, [])
  useEffect(() => {
    if (PREVIEW_MODE) return
    api.session().then((state) => { if (state?.authenticated) { setAuthenticated(true); loadData() } }).catch(() => setLive(false))
  }, [loadData])
  useEffect(() => {
    if (!authenticated || PREVIEW_MODE) return
    loadData()
    const timer = window.setInterval(loadData, 7000)
    return () => window.clearInterval(timer)
  }, [authenticated, loadData])
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const oauth = params.get('oauth')
    if (oauth === 'connected') notify('Instagram account connected.')
    else if (oauth === 'error') { const reason = params.get('reason'); notify(reason === 'cancelled' ? 'Instagram connection was cancelled.' : reason === 'state' ? 'The connection expired. Start the Meta login again.' : reason === 'configuration' ? 'Meta OAuth or token encryption is not configured in .env.' : reason === 'meta' ? 'Meta rejected the connection. Check the app permissions and backend logs.' : 'Instagram connection could not be completed. Try again.') }
  }, [notify])
  const login = async (username, password) => {
    setLoginBusy(true); setLoginError('')
    try { await api.login(username, password); setAuthenticated(true); await loadData() } catch (e) { setLoginError(e.message) } finally { setLoginBusy(false) }
  }
  const logout = async () => { if (!PREVIEW_MODE) await api.logout().catch(() => {}); setAuthenticated(false); if (PREVIEW_MODE) notify('Preview mode does not use a sign-in session.') }
  const connect = async () => {
    if (PREVIEW_MODE) { notify('Connect Meta after configuring the live API environment.'); return }
    try { await api.connect() } catch (e) { notify(e.message) }
  }
  const updateNiche = async (account, niche) => {
    setAccounts(current => current.map(item => item.id === account.id ? { ...item, niche } : item))
    if (PREVIEW_MODE) return
    try { await api.updateAccount(account.id, { niche }) }
    catch (e) { setAccounts(current => current.map(item => item.id === account.id ? { ...item, niche: account.niche } : item)); notify(e.message) }
  }
  const disconnectAccount = async (account) => {
    if (!window.confirm(`Disconnect @${account.username} from this workspace?`)) return false
    try {
      await api.disconnectAccount(account.id)
      setAccounts(current => current.filter(item => item.id !== account.id))
      setCampaignTargets(current => current.filter(id => id !== account.id))
      notify(`@${account.username} disconnected.`)
      return true
    } catch (e) {
      notify(e.message)
      return false
    }
  }
  const addCampaign = (result) => { setCampaigns(current => [result, ...current]); setCampaignTemplate(null); setCampaignTargets([]); setPage('campaigns'); loadData() }
  const reuseCampaign = (campaign) => { setCampaignTemplate(campaign); setCampaignTargets(campaign.account_ids || []); setPage('publish') }
  const newCampaign = () => { setCampaignTemplate(null); setCampaignTargets([]); setPage('publish') }
  const pageTitle = { overview: 'Overview', accounts: 'Accounts', publish: 'Publishing desk', campaigns: 'Campaigns', analytics: 'Analytics', queue: 'Publishing queue', settings: 'Settings' }[page] || 'Overview'
  if (!authenticated && !PREVIEW_MODE) return <Login onLogin={login} loading={loginBusy} error={loginError} />
  return <div className="app-shell"><div className={`mobile-scrim ${mobileNav ? 'show' : ''}`} onClick={() => setMobileNav(false)} /><div className={`sidebar-wrap ${mobileNav ? 'open' : ''}`}><Sidebar page={page} setPage={(value) => { if (value === 'publish') setCampaignTemplate(null); setPage(value); setMobileNav(false) }} onConnect={connect} onLogout={logout} live={live} accountCount={accounts.length} /></div><main className="main-area"><Header title={pageTitle} onConnect={connect} preview={PREVIEW_MODE} /><div className="mobile-header"><button className="icon-button" onClick={() => setMobileNav(true)}><Command size={19} /></button><Brand /><button className="icon-button" onClick={connect}><Plus size={19} /></button></div><div className="content-area">{page === 'overview' && <Overview accounts={accounts} campaigns={campaigns} analytics={analytics} preview={PREVIEW_MODE} setPage={setPage} onConnect={connect} onCreateCampaign={newCampaign} />}{page === 'accounts' && <AccountsPage accounts={accounts} preview={PREVIEW_MODE} onConnect={connect} onNicheChange={updateNiche} onDisconnect={disconnectAccount} onPublishSelected={(ids) => { setCampaignTemplate(null); setCampaignTargets(ids); setPage('publish') }} />}{page === 'publish' && <PublishPage accounts={accounts} preview={PREVIEW_MODE} systemStatus={systemStatus} initialSelectedIds={campaignTargets} initialCampaign={campaignTemplate} onCampaignCreated={addCampaign} />}{page === 'campaigns' && <CampaignsPage campaigns={campaigns} preview={PREVIEW_MODE} setPage={setPage} onReuse={reuseCampaign} onNewCampaign={newCampaign} />}{page === 'analytics' && <AnalyticsPage preview={PREVIEW_MODE} analytics={analytics} accounts={accounts} setPage={setPage} />}{page === 'queue' && <QueuePage jobs={jobs} summary={queueSummary} preview={PREVIEW_MODE} onRetryCampaign={async (id) => { const result = await api.retryCampaign(id); notify(`${result.queued} failed job${result.queued === 1 ? '' : 's'} queued for retry.`); await loadData() }} onResolveJob={async (id, body) => { await api.resolveJob(id, body); notify(body.published ? 'Job recorded as published.' : 'Job queued for retry.'); await loadData() }} />}{page === 'settings' && <SettingsPage preview={PREVIEW_MODE} onConnect={connect} live={live} systemStatus={systemStatus} />}</div><footer className="app-footer"><span>MassMedia Manager <b>·</b> Workspace overview</span><span><span className={`footer-status ${live ? 'online' : ''}`} />{live ? 'Connected' : PREVIEW_MODE ? 'Preview mode' : 'API disconnected'}<span>·</span> Meta Graph API</span></footer></main>{toast && <div className="toast"><CheckCircle2 size={16} />{toast}<button onClick={() => setToast('')}><X size={14} /></button></div>}</div>
}
