import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import MermaidRenderer from './components/MermaidRenderer';
import { 
  Database, Settings, ChevronRight, Activity, Terminal, 
  Download, MessageSquare, X, Send, RefreshCw, LogOut, CheckCircle2, AlertTriangle,
  Shield, AlertOctagon, TrendingUp, Cpu, Server, Layers, HelpCircle, ClipboardList, CheckSquare
} from 'lucide-react';
import { PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import DashboardCharts from './DashboardCharts';
import './App.css';

const API_BASE = window.location.origin.includes(':5173')
  ? "http://localhost:8501"
  : window.location.origin;

export default function App() {
  // App states
  const [dbUri, setDbUri] = useState('');
  const [models, setModels] = useState([]);
  const [selectedModel, setSelectedModel] = useState('github/gpt-4o');
  const [runAgentic, setRunAgentic] = useState(false);
  const [dbConnected, setDbConnected] = useState(false);
  const [schemaDetails, setSchemaDetails] = useState(null);
  const [schemaDiff, setSchemaDiff] = useState(null);
  
  // Generation & Pipeline states
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState('summary');
  const [pipelineSteps, setPipelineSteps] = useState([]);
  
  // Query Analyzer states
  const [queryText, setQueryText] = useState('');
  const [queryAnalysisResult, setQueryAnalysisResult] = useState(null);
  const [isAnalyzingQuery, setIsAnalyzingQuery] = useState(false);
  
  const [pipelineProgress, setPipelineProgress] = useState(0);
  const [telemetryLogs, setTelemetryLogs] = useState([]);
  const [showTelemetry, setShowTelemetry] = useState(true);
  
  // Report & Chat states
  const [report, setReport] = useState(null);
  const [chatDrawerOpen, setChatDrawerOpen] = useState(false);
  const [chatQuestion, setChatQuestion] = useState('');
  const [chatHistory, setChatHistory] = useState([]);
  const [chatLoading, setChatLoading] = useState(false);

  // Interactive UI checkboxes / states
  const [auditedIssues, setAuditedIssues] = useState(new Set());
  const [plannedActions, setPlannedActions] = useState(new Set());
  const [expandedIssues, setExpandedIssues] = useState(new Set());
  const [expandedActions, setExpandedActions] = useState(new Set());
  const [mitigatedRisks, setMitigatedRisks] = useState(new Set());
  const [riskImpacts, setRiskImpacts] = useState({});

  const chatEndRef = useRef(null);

  // Load models on mount
  useEffect(() => {
    // Dynamically apply a solid light-grey background blended with the wallpaper image at 15% opacity
    document.body.style.background = `linear-gradient(rgba(248, 250, 252, 0.85), rgba(248, 250, 252, 0.85)), url(${API_BASE}/api/wallpaper) no-repeat center center fixed`;
    document.body.style.backgroundSize = 'cover';

    const fetchModels = async () => {
      try {
        const res = await axios.get(`${API_BASE}/api/models`);
        setModels(res.data.models);
        if (res.data.models.length > 0) {
          const defaultModel = res.data.models.find(m => m.id === 'github/gpt-4o') || res.data.models[0];
          setSelectedModel(defaultModel.id);
        }
      } catch (err) {
        console.error("Failed to load models list:", err);
      }
    };
    fetchModels();
  }, []);

  // Auto-scroll chat drawer
  useEffect(() => {
    if (chatEndRef.current) {
      chatEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [chatHistory, chatLoading]);

  // DB Connection handler
  const handleConnect = async (e) => {
    e.preventDefault();
    if (!dbUri.trim()) return;
    
    setLoading(true);
    setPipelineSteps([
      { label: 'Resolving database URI', state: 'running' },
      { label: 'Establishing connection', state: 'pending' },
      { label: 'Reading schemas', state: 'pending' }
    ]);
    setPipelineProgress(15);
    setTelemetryLogs(['Initializing inspection harness...']);

    try {
      setTimeout(() => {
        setPipelineSteps(prev => [
          { label: 'Resolving database URI', state: 'done' },
          { label: 'Establishing connection', state: 'running' },
          { label: 'Reading schemas', state: 'pending' }
        ]);
        setPipelineProgress(45);
        setTelemetryLogs(prev => [...prev, 'URI parsed successfully. Testing driver handshake...', 'TCP socket connected.']);
      }, 800);

      const res = await axios.post(`${API_BASE}/api/connect`, { db_uri: dbUri.trim() });
      
      setTimeout(async () => {
        setPipelineSteps([
          { label: 'Resolving database URI', state: 'done' },
          { label: 'Establishing connection', state: 'done' },
          { label: 'Reading schemas', state: 'done' }
        ]);
        setPipelineProgress(100);
        setTelemetryLogs(prev => [
          ...prev, 
          `Driver connection handshake OK.`,
          `Metadata retrieved: found ${res.data.all_objects.length} tables/collections.`
        ]);
        setSchemaDetails(res.data);
        setDbConnected(true);
        setLoading(false);
        
        // Fetch schema diff
        try {
          const diffRes = await axios.post(`${API_BASE}/api/schema-diff`, { db_uri: dbUri });
          if (diffRes.data) {
            setSchemaDiff(diffRes.data);
          }
        } catch (diffErr) {
          console.error("Schema diff failed:", diffErr);
        }
      }, 1600);

    } catch (err) {
      console.error(err);
      setPipelineSteps(prev => prev.map(s => s.state === 'running' ? { ...s, state: 'pending' } : s));
      setTelemetryLogs(prev => [...prev, `❌ Connection error: ${err.response?.data?.detail || err.message}`]);
      setLoading(false);
      alert(`Connection failed: ${err.response?.data?.detail || err.message}`);
    }
  };

  const handleDisconnect = () => {
    setDbConnected(false);
    setSchemaDetails(null);
    setReport(null);
    setChatHistory([]);
    setAuditedIssues(new Set());
    setPlannedActions(new Set());
    setExpandedIssues(new Set());
    setExpandedActions(new Set());
    setMitigatedRisks(new Set());
    setRiskImpacts({});
  };

  // Report generation handler
  const handleGenerateReport = async (bypass = false) => {
    const shouldBypass = typeof bypass === 'boolean' ? bypass : false;
    setLoading(true);
    setPipelineProgress(10);
    setPipelineSteps([
      { label: 'Analyzing table structures', state: 'running' },
      { label: 'Extracting profile statistics', state: 'pending' },
      { label: 'Generating database report', state: 'pending' }
    ]);
    setTelemetryLogs(['Extracting metadata summaries...']);

    try {
      setTimeout(() => {
        setPipelineSteps([
          { label: 'Analyzing table structures', state: 'done' },
          { label: 'Extracting profile statistics', state: 'running' },
          { label: 'Generating database report', state: 'pending' }
        ]);
        setPipelineProgress(40);
        setTelemetryLogs(prev => [...prev, 'Reading index statistics...', 'Profiling column cardinality...']);
      }, 700);

      setTimeout(() => {
        setPipelineSteps([
          { label: 'Analyzing table structures', state: 'done' },
          { label: 'Extracting profile statistics', state: 'done' },
          { label: 'Generating database report', state: 'running' }
        ]);
        setPipelineProgress(70);
        setTelemetryLogs(prev => [...prev, `Requesting LLM synthesis from model: ${selectedModel}`, 'Waiting for structured agent analysis...']);
      }, 1500);

      const res = await axios.post(`${API_BASE}/api/generate-report`, {
        db_uri: dbUri.trim(),
        model_name: selectedModel,
        run_agentic: runAgentic,
        bypass_cache: shouldBypass
      });

      setTimeout(() => {
        setPipelineSteps([
          { label: 'Analyzing table structures', state: 'done' },
          { label: 'Extracting profile statistics', state: 'done' },
          { label: 'Generating database report', state: 'done' }
        ]);
        setPipelineProgress(100);
        setTelemetryLogs(prev => [...prev, 'Report generation succeeded.', 'Loaded analysis into workspace.']);
        setReport(res.data.report);
        setLoading(false);
        setActiveTab('summary');
        
        // Reset interactive checkmarks
        setAuditedIssues(new Set());
        setPlannedActions(new Set());
        setMitigatedRisks(new Set());
        setRiskImpacts({});
      }, 2200);

    } catch (err) {
      console.error(err);
      setPipelineSteps(prev => prev.map(s => s.state === 'running' ? { ...s, state: 'pending' } : s));
      setTelemetryLogs(prev => [...prev, `❌ Analysis failure: ${err.response?.data?.detail || err.message}`]);
      setLoading(false);
      alert(`Analysis failed: ${err.response?.data?.detail || err.message}`);
    }
  };

  // Chat QA handlers
  const handleSendChat = async (e) => {
    e.preventDefault();
    if (!chatQuestion.trim() || chatLoading || !report) return;

    const question = chatQuestion.trim();
    setChatQuestion('');
    setChatHistory(prev => [...prev, { role: 'human', content: question }]);
    setChatLoading(true);

    try {
      const res = await axios.post(`${API_BASE}/api/chat`, {
        model_name: selectedModel,
        schema_ddl: schemaDetails?.schema_ddl || '',
        report_summary: report.executive_summary,
        question: question,
        chat_history: chatHistory
      });

      setChatHistory(prev => [...prev, { role: 'ai', content: res.data.answer }]);
    } catch (err) {
      console.error(err);
      setChatHistory(prev => [...prev, { role: 'ai', content: `❌ Error: ${err.response?.data?.detail || err.message}` }]);
    } finally {
      setChatLoading(false);
    }
  };

  // PDF download handler
  const handleExportPDF = async () => {
    if (!report) return;
    try {
      const response = await axios.post(`${API_BASE}/api/export-pdf`, report, {
        responseType: 'blob'
      });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;

      // Extract database name from connection string for the filename
      let pdfName = 'de-buddy-report.pdf';
      if (dbUri) {
        try {
          let raw = dbUri.trim().replace(/\?.*$/, '').replace(/\/+$/, ''); // strip query params & trailing slashes
          let dbName = '';

          if (raw.includes('://')) {
            // URI format: postgresql://user:pass@host:5432/mydb or sqlite:///path/to/file.db
            const afterScheme = raw.split('://').slice(1).join('://');
            // For sqlite:/// the afterScheme starts with /path/to/file.db
            // For postgres:// it's user:pass@host:port/dbname
            const lastSlash = afterScheme.lastIndexOf('/');
            if (lastSlash !== -1) {
              dbName = afterScheme.substring(lastSlash + 1);
            }
          } else if (raw.includes('/') || raw.includes('\\')) {
            // File path: /path/to/sample.db or C:\path\to\sample.db
            const parts = raw.replace(/\\/g, '/').split('/');
            dbName = parts[parts.length - 1];
          } else {
            // Plain name: sample.db or mydb
            dbName = raw;
          }

          // Clean up: strip file extensions (.db, .sqlite, .sqlite3) and sanitize
          dbName = dbName.replace(/\.(db|sqlite|sqlite3)$/i, '').replace(/[^a-zA-Z0-9_\-]/g, '');
          if (dbName) {
            pdfName = `${dbName}-report.pdf`;
          }
        } catch (_) { /* fallback to default name */ }
      }

      link.setAttribute('download', pdfName);
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    } catch (err) {
      console.error("PDF generation error:", err);
      alert("Failed to export PDF report.");
    }
  };

  // Parsing helper functions
  const parseIssue = (issueStr) => {
    const clean = issueStr.replace(/^\d+\.\s+/, '');
    const colonIdx = clean.indexOf(':');
    if (colonIdx !== -1) {
      return {
        title: clean.slice(0, colonIdx).trim(),
        desc: clean.slice(colonIdx + 1).trim()
      };
    }
    return { title: "Issue Details", desc: clean };
  };

  const parseAction = (actionStr) => {
    const clean = actionStr.replace(/^\d+\.\s+/, '');
    const colonIdx = clean.indexOf(':');
    if (colonIdx !== -1) {
      return {
        title: clean.slice(0, colonIdx).trim(),
        desc: clean.slice(colonIdx + 1).trim()
      };
    }
    return { title: "Action Plan", desc: clean };
  };

  const parseRisksAndMitigations = (text) => {
    if (!text) return [];
    
    const lines = text.split('\n');
    const pairs = [];
    let currentRisk = '';
    let currentMitigation = '';
    
    for (let line of lines) {
      const clean = line.trim();
      if (!clean) continue;
      
      const lower = clean.toLowerCase();
      
      // 1. If line contains BOTH risk and mitigation separated by | or keywords
      if (lower.includes('risk') && (lower.includes('mitigation') || lower.includes('|'))) {
        if (clean.includes('|')) {
          const parts = clean.split('|');
          pairs.push({
            risk: parts[0].replace(/^[-*\d.\s]*(risk:?)/i, '').trim(),
            mitigation: parts[1].replace(/^(mitigation:?)/i, '').trim()
          });
          continue;
        }
        const mitIdx = lower.indexOf('mitigation:');
        if (mitIdx !== -1) {
          const riskPart = clean.slice(0, mitIdx).replace(/^[-*\d.\s]*(risk:?)/i, '').trim().replace(/[:\-\s|]+$/, '');
          const mitPart = clean.slice(mitIdx + 11).trim();
          pairs.push({ risk: riskPart, mitigation: mitPart });
          continue;
        }
      }
      
      // 2. If it is a separate Mitigation line, attach to the current active Risk!
      if (lower.includes('mitigation') || lower.includes('resolution')) {
        const mitContent = clean.replace(/^[-*\d.\s]*(mitigation:?|resolution:?)/i, '').trim();
        if (currentRisk) {
          currentMitigation = mitContent;
          pairs.push({ risk: currentRisk, mitigation: currentMitigation });
          currentRisk = '';
          currentMitigation = '';
        } else if (pairs.length > 0) {
          pairs[pairs.length - 1].mitigation = mitContent;
        }
        continue;
      }
      
      // 3. If it is a separate Risk line, save it as current active Risk
      if (lower.includes('risk') || lower.startsWith('-') || lower.startsWith('*') || /^\d+\./.test(clean)) {
        if (currentRisk) {
          pairs.push({ risk: currentRisk, mitigation: 'See technical recommendations.' });
        }
        currentRisk = clean.replace(/^[-*\d.\s]*(risk:?)/i, '').trim();
        currentMitigation = '';
        continue;
      }
      
      // Append text
      if (currentRisk) {
        currentRisk += ' ' + clean;
      }
    }
    
    if (currentRisk) {
      pairs.push({ risk: currentRisk, mitigation: 'See technical recommendations.' });
    }
    
    return pairs.filter(p => p.risk.trim().length > 0);
  };

  // Toggle helpers
  const toggleIssueAudited = (idx) => {
    setAuditedIssues(prev => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  const toggleActionPlanned = (idx) => {
    setPlannedActions(prev => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  const toggleIssueExpanded = (idx) => {
    setExpandedIssues(prev => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  const toggleActionExpanded = (idx) => {
    setExpandedActions(prev => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  // Inline markdown renderer
  const renderMarkdown = (text) => {
    if (!text) return null;
    
    const parts = text.split(/(```[\s\S]*?```)/g);
    
    return parts.map((part, index) => {
      if (part.startsWith('```')) {
        const isMermaid = part.includes('```mermaid') || part.includes('erDiagram') || part.includes('classDiagram') || part.includes('flowchart');
        const content = part.replace(/```[a-zA-Z]*\n?([\s\S]*?)```/g, '$1').trim();
        
        if (isMermaid) {
          return (
            <div key={index} style={{ margin: '16px 0', background: '#f8fafc', padding: '16px', borderRadius: '12px', border: '1px solid var(--border-dark)', overflowX: 'auto' }}>
              <MermaidRenderer chartDefinition={content} />
            </div>
          );
        }
        return <pre key={index}>{content}</pre>;
      }
      
      const lines = part.split('\n');
      return lines.map((line, lIdx) => {
        const trimmed = line.trim();
        
        // Handle markdown headings (# Header)
        if (trimmed.startsWith('#')) {
          const match = trimmed.match(/^(#+)\s*(.*)$/);
          if (match) {
            const level = match[1].length;
            const content = match[2];
            const headingStyle = {
              color: 'var(--text-dark)',
              fontWeight: 800,
              marginTop: level === 1 ? '20px' : level === 2 ? '16px' : '12px',
              marginBottom: '8px',
              fontSize: level === 1 ? '1.4rem' : level === 2 ? '1.25rem' : level === 3 ? '1.1rem' : '1rem',
              display: 'block'
            };
            
            if (level === 1) return <h1 key={lIdx} style={headingStyle}>{formatInline(content)}</h1>;
            if (level === 2) return <h2 key={lIdx} style={headingStyle}>{formatInline(content)}</h2>;
            if (level === 3) return <h3 key={lIdx} style={headingStyle}>{formatInline(content)}</h3>;
            return <h4 key={lIdx} style={headingStyle}>{formatInline(content)}</h4>;
          }
        }
        
        if (trimmed.startsWith('>')) {
          const clean = trimmed.replace(/^>\s*/, '');
          return <blockquote key={lIdx}>{formatInline(clean)}</blockquote>;
        }
        if (trimmed.startsWith('*') || trimmed.startsWith('-')) {
          const clean = trimmed.replace(/^[-*]\s*/, '');
          return <li key={lIdx}>{formatInline(clean)}</li>;
        }
        if (trimmed === '') return <br key={lIdx} />;
        return <p key={lIdx} style={{ marginBottom: '8px' }}>{formatInline(line)}</p>;
      });
    });
  };

  const formatInline = (str) => {
    const parts = str.split(/(\*\*.*?\*\*)/g);
    return parts.map((part, idx) => {
      if (part.startsWith('**') && part.endsWith('**')) {
        return <strong key={idx}>{part.slice(2, -2)}</strong>;
      }
      return part;
    });
  };

  return (
    <div className="app-container">
      {/* Sidebar Panel */}
      <div className="sidebar glass-panel">
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '24px' }}>
          <Database size={24} color="#5F3BEE" />
          <h2 style={{ fontSize: '1.25rem', fontWeight: 800 }}>Workspace Settings</h2>
        </div>

        <div className="sidebar-section">
          <div className="sidebar-section-title">
            <Settings size={16} /> Agent Config
          </div>
          
          <div className="form-group">
            <label className="form-label">Active Model</label>
            <select 
              className="form-select"
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              disabled={loading}
            >
              {models.map(m => (
                <option key={m.id} value={m.id}>{m.name}</option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label className="form-label">Analysis Mode</label>
            <div className="radio-group">
              <div 
                className={`radio-card ${!runAgentic ? 'active' : ''}`}
                onClick={() => !loading && setRunAgentic(false)}
              >
                <div style={{ marginTop: '2px' }}>
                  <input type="radio" checked={!runAgentic} readOnly />
                </div>
                <div>
                  <div className="radio-title">Standard (Fast)</div>
                  <div className="radio-desc">Generates the report in 5-15 seconds using direct LLM analysis.</div>
                </div>
              </div>
              
              <div 
                className={`radio-card ${runAgentic ? 'active' : ''}`}
                onClick={() => !loading && setRunAgentic(true)}
              >
                <div style={{ marginTop: '2px' }}>
                  <input type="radio" checked={runAgentic} readOnly />
                </div>
                <div>
                  <div className="radio-title">Agentic (Deep Scan)</div>
                  <div className="radio-desc">Launches multi-agent quality optimization audits (takes 1-3 minutes).</div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="sidebar-section" style={{ marginTop: 'auto' }}>
          <div className="sidebar-section-title">
            <Database size={16} /> Connection
          </div>
          
          <form onSubmit={handleConnect}>
            <div className="form-group">
              <label className="form-label">Database URI</label>
              <input 
                type="text"
                className="form-input"
                placeholder="postgresql://user:pass@host:5432/db"
                value={dbUri}
                onChange={(e) => setDbUri(e.target.value)}
                disabled={loading || dbConnected}
              />
            </div>
            
            {!dbConnected ? (
              <button className="btn btn-primary" type="submit" disabled={loading || !dbUri.trim()}>
                Connect Workspace
              </button>
            ) : (
              <button className="btn btn-secondary" type="button" onClick={handleDisconnect} disabled={loading}>
                <LogOut size={16} /> Disconnect
              </button>
            )}
          </form>
        </div>
      </div>

      {/* Main Panel */}
      <div className="main-content">
        {/* Loading activity pipeline */}
        {loading && (
          <div className="activity-pipeline glass-panel">
            <div className="pipeline-title">
              <Activity className="pipeline-step running" size={20} />
              📡 Diagnostic Pipeline Activity
            </div>
            <div className="pipeline-progress">
              <div className="pipeline-progress-bar" style={{ width: `${pipelineProgress}%` }}></div>
            </div>
            <div className="pipeline-steps">
              {pipelineSteps.map((step, idx) => (
                <div key={idx} className={`pipeline-step ${step.state}`}>
                  <span>
                    {step.state === 'done' ? '🟢' : step.state === 'running' ? '🔵' : '⚫'}
                  </span>
                  <span>{step.label} {step.state === 'running' ? '(running...)' : ''}</span>
                </div>
              ))}
            </div>

            <div className="telemetry-box">
              <div className="telemetry-title" onClick={() => setShowTelemetry(!showTelemetry)}>
                <Terminal size={14} style={{ display: 'inline', marginRight: '6px' }} />
                System Telemetry {showTelemetry ? '▼' : '►'}
              </div>
              {showTelemetry && (
                <div className="telemetry-logs">
                  {telemetryLogs.map((log, idx) => (
                    <div key={idx}>• {log}</div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Database Connected Welcome Screen */}
        {!loading && !report && (
          <div className="welcome-container">
            <div className="brand-header">
              <img src={`${API_BASE}/api/logo`} className="brand-logo" alt="DE Buddy Logo" onError={(e) => {e.target.style.display='none'}} />
              <h1 className="brand-title">DE Buddy</h1>
            </div>
            <p className="welcome-description">
              Enter your database connection string on the left to generate practical, implementation-ready analytics and engineering recommendations.
            </p>

            {dbConnected && (
              <div className="glass-panel" style={{ padding: '30px', width: '100%', maxWidth: '500px', animation: 'fadeIn 0.3s ease' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', color: '#16a34a', fontWeight: 700, marginBottom: '16px', justifyContent: 'center' }}>
                  <CheckCircle2 size={20} /> Connection Verified
                </div>
                <div style={{ textAlign: 'left', fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '24px', background: 'rgba(15,23,42,0.03)', padding: '12px', borderRadius: '8px', wordBreak: 'break-all' }}>
                  <strong>Target Connection:</strong> {dbUri}
                </div>
                <button className="btn btn-primary" onClick={() => handleGenerateReport(false)}>
                  Generate Architecture Report
                </button>
              </div>
            )}
            
            {!dbConnected && (
              <div className="glass-panel" style={{ padding: '24px 30px', display: 'flex', alignItems: 'center', gap: '12px', color: '#b45309', background: 'rgba(251, 191, 36, 0.05)', borderColor: 'rgba(251, 191, 36, 0.2)' }}>
                <AlertTriangle size={20} />
                <span style={{ fontSize: '0.95rem', fontWeight: 500 }}>Please connect to a workspace using the sidebar to begin.</span>
              </div>
            )}
          </div>
        )}

        {/* Report Content Viewer */}
        {!loading && report && (
          <div style={{ animation: 'fadeIn 0.3s ease' }}>
            <div className="report-header">
              <div>
                <h1 className="report-header-title">Database Report</h1>
              </div>
              <div className="report-actions">
                <button className="btn btn-secondary" onClick={handleExportPDF}>
                  <Download size={16} /> Export PDF
                </button>
                <button className="btn btn-primary" onClick={() => handleGenerateReport(true)}>
                  <RefreshCw size={16} /> Regenerate
                </button>
              </div>
            </div>

            {/* Navigation Tabs */}
            <div className="report-tabs">
              <button className={`report-tab ${activeTab === 'summary' ? 'active' : ''}`} onClick={() => setActiveTab('summary')}><Activity size={14} /> Summary</button>
              <button className={`report-tab ${activeTab === 'diff' ? 'active' : ''}`} onClick={() => setActiveTab('diff')}><RefreshCw size={14} /> Schema Diff</button>
              <button className={`report-tab ${activeTab === 'analyzer' ? 'active' : ''}`} onClick={() => setActiveTab('analyzer')}><Terminal size={14} /> Query Analyzer</button>
              <button className={`report-tab ${activeTab === 'diagram' ? 'active' : ''}`} onClick={() => setActiveTab('diagram')}><Layers size={14} /> Diagram</button>
              <button className={`report-tab ${activeTab === 'reasoning' ? 'active' : ''}`} onClick={() => setActiveTab('reasoning')}><HelpCircle size={14} /> Reasoning</button>
              <button className={`report-tab ${activeTab === 'assumptions' ? 'active' : ''}`} onClick={() => setActiveTab('assumptions')}><ClipboardList size={14} /> Assumptions</button>
              <button className={`report-tab ${activeTab === 'validation' ? 'active' : ''}`} onClick={() => setActiveTab('validation')}><CheckCircle2 size={14} /> Validation</button>
              <button className={`report-tab ${activeTab === 'steps' ? 'active' : ''}`} onClick={() => setActiveTab('steps')}><Settings size={14} /> Steps</button>
              <button className={`report-tab ${activeTab === 'risks' ? 'active' : ''}`} onClick={() => setActiveTab('risks')}><AlertOctagon size={14} /> Risks</button>
            </div>

            {/* Tab content renders */}
            <div className="glass-panel" style={{ padding: '30px 40px', minHeight: '400px' }}>
              
              {activeTab === 'summary' && (
                <div className="report-content-panel">
                  <h2 className="report-section-header">Executive Summary</h2>
                  
                  {/* Executive KPI Cards Grid */}
                  <div className="metrics-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))' }}>
                    
                    {/* Quality Score Donut */}
                    {report.data_quality_score !== undefined && (
                      <div className="metric-card" style={{ padding: '10px 15px', position: 'relative' }}>
                        <div style={{ height: '70px', width: '70px', position: 'absolute', right: '10px', top: '50%', transform: 'translateY(-50%)' }}>
                          <ResponsiveContainer width="100%" height="100%">
                            <PieChart>
                              <Pie
                                data={[
                                  { name: 'Score', value: report.data_quality_score },
                                  { name: 'Remaining', value: 100 - report.data_quality_score }
                                ]}
                                innerRadius={22}
                                outerRadius={30}
                                startAngle={90}
                                endAngle={-270}
                                dataKey="value"
                                stroke="none"
                              >
                                <Cell fill={report.data_quality_score >= 80 ? '#10b981' : report.data_quality_score >= 60 ? '#f59e0b' : '#ef4444'} />
                                <Cell fill="rgba(15, 23, 42, 0.05)" />
                              </Pie>
                            </PieChart>
                          </ResponsiveContainer>
                          <div style={{ position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-dark)' }}>
                            {report.data_quality_score}
                          </div>
                        </div>
                        <div className="metric-info" style={{ marginRight: '80px' }}>
                          <div className="metric-label" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}><Shield size={14} /> Quality Score</div>
                          <div className="metric-val" style={{ fontSize: '0.85rem', fontWeight: 500, color: 'var(--text-muted)', marginTop: '4px', lineHeight: 1.3 }}>
                            {report.data_quality_reasoning || "AI assessment of schema health."}
                          </div>
                        </div>
                      </div>
                    )}

                    <div className="metric-card">
                      <div className="metric-icon-box"><Server size={20} /></div>
                      <div className="metric-info">
                        <div className="metric-label">Tables / Collections</div>
                        <div className="metric-val">{schemaDetails?.all_objects?.length || 0}</div>
                      </div>
                    </div>
                    <div className="metric-card">
                      <div className="metric-icon-box"><TrendingUp size={20} /></div>
                      <div className="metric-info">
                        <div className="metric-label">Workload Profile</div>
                        <div className="metric-val" style={{ fontSize: '1.1rem', textTransform: 'capitalize' }}>
                          {schemaDetails?.profile_metadata?.workload_type || 'OLTP / Analytics'}
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="report-body-text">{renderMarkdown(report.executive_summary)}</div>

                  <h2 className="report-section-header" style={{ marginTop: '32px' }}>Schema Analytics</h2>
                  <DashboardCharts 
                    metrics={schemaDetails?.object_metrics} 
                    profileNode={null} 
                  />

                  <div style={{ marginTop: '40px', borderTop: '1px solid var(--border-dark)', paddingTop: '32px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
                      <h2 className="report-section-header" style={{ marginBottom: 0 }}>Key Issues Found</h2>
                      <span style={{ fontSize: '0.85rem', fontWeight: 600, color: '#16a34a', background: 'rgba(22, 163, 74, 0.08)', padding: '6px 12px', borderRadius: '20px' }}>
                        Audited: {auditedIssues.size} of {report.key_issues?.length || 0}
                      </span>
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                      {report.key_issues?.map((issue, idx) => {
                        const parsed = parseIssue(issue);
                        const isHigh = idx < 2 || parsed.title.toLowerCase().includes('critical') || parsed.title.toLowerCase().includes('missing index');
                        const severity = isHigh ? 'high' : idx === 2 ? 'medium' : 'low';
                        const isExpanded = expandedIssues.has(idx);
                        const isChecked = auditedIssues.has(idx);
                        
                        return (
                          <div key={idx} className={`interactive-card ${severity} ${isChecked ? 'completed' : ''}`}>
                            <div className="card-header-flex">
                              <div className="card-title-group">
                                <span className={`severity-badge severity-${severity}`}>
                                  {severity === 'high' ? '🚨 Critical' : severity === 'medium' ? '⚠️ Warning' : 'ℹ️ Info'}
                                </span>
                                <h3 className="card-title">{parsed.title}</h3>
                              </div>
                              <button className="expand-toggle-btn" onClick={() => toggleIssueExpanded(idx)}>
                                {isExpanded ? 'Hide Details' : 'Show Details'}
                              </button>
                            </div>
                            
                            {isExpanded && (
                              <div className="card-body-text" style={{ animation: 'fadeIn 0.2s ease' }}>
                                {renderMarkdown(parsed.desc)}
                              </div>
                            )}

                            <div className="card-actions-row">
                              <label className={`interactive-checkbox ${isChecked ? 'checked' : ''}`}>
                                <input 
                                  type="checkbox" 
                                  checked={isChecked} 
                                  onChange={() => toggleIssueAudited(idx)} 
                                />
                                <span>Mark as Reviewed</span>
                              </label>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  <div style={{ marginTop: '40px', borderTop: '1px solid var(--border-dark)', paddingTop: '32px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
                      <h2 className="report-section-header" style={{ marginBottom: 0 }}>Recommended Action Roadmap</h2>
                      <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--primary)', background: 'var(--primary-light)', padding: '6px 12px', borderRadius: '20px' }}>
                        Planned: {plannedActions.size} of {report.recommended_actions?.length || 0}
                      </span>
                    </div>

                    <div className="roadmap-container">
                      {report.recommended_actions?.map((action, idx) => {
                        const parsed = parseAction(action);
                        const isExpanded = expandedActions.has(idx);
                        const isPlanned = plannedActions.has(idx);
                        
                        return (
                          <div key={idx} className="roadmap-node">
                            <div className={`roadmap-marker ${isPlanned ? 'completed' : ''}`}>
                              {idx + 1}
                            </div>
                            
                            <div className={`interactive-card low ${isPlanned ? 'completed' : ''}`} style={{ marginLeft: '12px' }}>
                              <div className="card-header-flex">
                                <div className="card-title-group">
                                  <span className={`severity-badge ${idx === 0 ? 'severity-high' : 'severity-medium'}`}>
                                    {idx === 0 ? 'Priority 1' : `Priority ${idx + 1}`}
                                  </span>
                                  <h3 className="card-title">{parsed.title}</h3>
                                </div>
                                <button className="expand-toggle-btn" onClick={() => toggleActionExpanded(idx)}>
                                  {isExpanded ? 'Hide Script' : 'View Script / SQL'}
                                </button>
                              </div>
                              
                              {isExpanded && (
                                <div className="card-body-text" style={{ animation: 'fadeIn 0.2s ease' }}>
                                  {renderMarkdown(parsed.desc)}
                                </div>
                              )}

                              <div className="card-actions-row">
                                <label className={`interactive-checkbox ${isPlanned ? 'checked' : ''}`}>
                                  <input 
                                    type="checkbox" 
                                    checked={isPlanned} 
                                    onChange={() => toggleActionPlanned(idx)} 
                                  />
                                  <span>Add to Deployment Plan</span>
                                </label>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              )}

              {activeTab === 'profile' && (
                <div className="report-content-panel">
                  <h2 className="report-section-header">Database Profile & Analytics</h2>
                  <DashboardCharts 
                    metrics={schemaDetails?.object_metrics} 
                    profileNode={renderMarkdown(report.database_profile)} 
                  />
                </div>
              )}

              {activeTab === 'diff' && (
                <div className="report-content-panel">
                  <h2 className="report-section-header">Schema Diff Tracker</h2>
                  {!schemaDiff ? (
                    <div style={{ color: 'var(--text-muted)' }}>No schema history found for this database. Make changes and reconnect to see the diff.</div>
                  ) : (!schemaDiff.has_history ? (
                    <div style={{ color: 'var(--text-muted)' }}>Initial snapshot taken. Reconnect later to view changes.</div>
                  ) : (schemaDiff.added_tables.length === 0 && schemaDiff.removed_tables.length === 0 && Object.keys(schemaDiff.added_columns).length === 0 && Object.keys(schemaDiff.removed_columns).length === 0) ? (
                    <div style={{ color: 'var(--text-muted)' }}>No changes detected since the last connection.</div>
                  ) : (
                    <div>
                      {schemaDiff.added_tables.length > 0 && (
                        <div style={{ marginBottom: '16px' }}>
                          <h3 style={{ color: '#10b981', fontSize: '1rem', marginBottom: '8px' }}>Added Tables/Collections:</h3>
                          <ul style={{ paddingLeft: '20px', color: '#10b981' }}>
                            {schemaDiff.added_tables.map(t => <li key={t}>+ {t}</li>)}
                          </ul>
                        </div>
                      )}
                      {schemaDiff.removed_tables.length > 0 && (
                        <div style={{ marginBottom: '16px' }}>
                          <h3 style={{ color: '#ef4444', fontSize: '1rem', marginBottom: '8px' }}>Removed Tables/Collections:</h3>
                          <ul style={{ paddingLeft: '20px', color: '#ef4444' }}>
                            {schemaDiff.removed_tables.map(t => <li key={t}>- {t}</li>)}
                          </ul>
                        </div>
                      )}
                      {Object.keys(schemaDiff.added_columns).length > 0 && (
                        <div style={{ marginBottom: '16px' }}>
                          <h3 style={{ color: '#10b981', fontSize: '1rem', marginBottom: '8px' }}>Added Columns/Fields:</h3>
                          <ul style={{ paddingLeft: '20px', color: '#10b981' }}>
                            {Object.entries(schemaDiff.added_columns).map(([t, cols]) => 
                              cols.map(c => <li key={`${t}-${c}`}>+ {t}.{c}</li>)
                            )}
                          </ul>
                        </div>
                      )}
                      {Object.keys(schemaDiff.removed_columns).length > 0 && (
                        <div style={{ marginBottom: '16px' }}>
                          <h3 style={{ color: '#ef4444', fontSize: '1rem', marginBottom: '8px' }}>Removed Columns/Fields:</h3>
                          <ul style={{ paddingLeft: '20px', color: '#ef4444' }}>
                            {Object.entries(schemaDiff.removed_columns).map(([t, cols]) => 
                              cols.map(c => <li key={`${t}-${c}`}>- {t}.{c}</li>)
                            )}
                          </ul>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {activeTab === 'diagram' && (
                <div className="report-content-panel">
                  <h2 className="report-section-header">Database Architecture Diagram</h2>
                  {report.architecture_diagram ? (
                    <MermaidRenderer chartDefinition={report.architecture_diagram} />
                  ) : (
                    <div style={{ color: 'var(--text-muted)', fontSize: '0.95rem' }}>No architecture diagram generated for this report.</div>
                  )}
                </div>
              )}

              {activeTab === 'analyzer' && (
                <div className="report-content-panel">
                  <h2 className="report-section-header">Query Performance Analyzer</h2>
                  <div style={{ marginBottom: '16px' }}>
                    <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', marginBottom: '8px' }}>Paste a SQL query below to get EXPLAIN metrics and AI optimization suggestions.</p>
                    <textarea 
                      value={queryText}
                      onChange={(e) => setQueryText(e.target.value)}
                      placeholder="SELECT * FROM users WHERE status = 'active'..."
                      style={{ width: '100%', height: '120px', background: 'var(--bg-light)', color: 'var(--text-dark)', border: '1px solid var(--border-dark)', borderRadius: '8px', padding: '12px', fontFamily: 'monospace', fontSize: '0.9rem', resize: 'vertical' }}
                    />
                    <button 
                      onClick={async () => {
                        if (!queryText.trim()) return;
                        setIsAnalyzingQuery(true);
                        setQueryAnalysisResult(null);
                        try {
                          const res = await axios.post(`${API_BASE}/api/analyze-query`, {
                            db_uri: dbUri,
                            model_name: selectedModel,
                            query: queryText
                          });
                          setQueryAnalysisResult(res.data);
                        } catch (err) {
                          setQueryAnalysisResult({ error: err.response?.data?.detail || err.message });
                        } finally {
                          setIsAnalyzingQuery(false);
                        }
                      }}
                      disabled={isAnalyzingQuery || !queryText.trim()}
                      className="primary-btn"
                      style={{ marginTop: '12px', padding: '8px 16px', fontSize: '0.9rem' }}
                    >
                      {isAnalyzingQuery ? <><RefreshCw size={14} className="spin" /> Analyzing...</> : <><Terminal size={14} /> Analyze Query</>}
                    </button>
                  </div>
                  
                  {queryAnalysisResult && (
                    <div style={{ marginTop: '24px', borderTop: '1px solid var(--border-dark)', paddingTop: '20px' }}>
                      {queryAnalysisResult.error ? (
                        <div style={{ color: '#ef4444', background: 'rgba(239, 68, 68, 0.1)', padding: '12px', borderRadius: '8px' }}>
                          Error: {queryAnalysisResult.error}
                        </div>
                      ) : (
                        <>
                          <div style={{ marginBottom: '20px' }}>
                            <h3 style={{ fontSize: '1rem', color: 'var(--text-dark)', marginBottom: '8px' }}>Raw EXPLAIN Plan:</h3>
                            <pre style={{ background: '#0f172a', color: '#e2e8f0', padding: '12px', borderRadius: '8px', overflowX: 'auto', fontSize: '0.85rem' }}>
                              {queryAnalysisResult.explain_output}
                            </pre>
                          </div>
                          <div>
                            <h3 style={{ fontSize: '1rem', color: 'var(--text-dark)', marginBottom: '8px' }}>AI Optimization Suggestions:</h3>
                            <div className="report-body-text">{renderMarkdown(queryAnalysisResult.analysis)}</div>
                          </div>
                        </>
                      )}
                    </div>
                  )}
                </div>
              )}

              {activeTab === 'reasoning' && (
                <div className="report-content-panel">
                  <h2 className="report-section-header">Reasoning & Calculations</h2>
                  <div className="report-body-text">{renderMarkdown(report.reasoning)}</div>
                </div>
              )}

              {activeTab === 'assumptions' && (
                <div className="report-content-panel">
                  <h2 className="report-section-header">Assumptions Made</h2>
                  <div className="report-body-text">{renderMarkdown(report.assumptions)}</div>
                </div>
              )}

              {activeTab === 'validation' && (
                <div className="report-content-panel">
                  <h2 className="report-section-header">Validation Steps</h2>
                  <div className="report-body-text">{renderMarkdown(report.next_validation_steps)}</div>
                </div>
              )}

              {activeTab === 'steps' && (
                <div className="report-content-panel">
                  <h2 className="report-section-header">Implementation Steps</h2>
                  <div className="report-body-text">{renderMarkdown(report.implementation_steps)}</div>
                </div>
              )}

              {activeTab === 'risks' && (
                <div className="report-content-panel">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
                    <h2 className="report-section-header" style={{ marginBottom: 0 }}>Risks & Mitigations Matrix</h2>
                    <span style={{ fontSize: '0.85rem', fontWeight: 600, color: '#16a34a', background: 'rgba(22, 163, 74, 0.08)', padding: '6px 12px', borderRadius: '20px' }}>
                      Mitigated: {mitigatedRisks.size} of {parseRisksAndMitigations(report.risks_and_mitigations).length}
                    </span>
                  </div>
                  
                  <div className="risk-split-grid">
                    {parseRisksAndMitigations(report.risks_and_mitigations).map((pair, idx) => {
                      const isMitigated = mitigatedRisks.has(idx);
                      const activeImpact = riskImpacts[idx] || 'Medium';
                      
                      return (
                        <div key={idx} className={`risk-split-card ${isMitigated ? 'completed' : ''}`}>
                          <div className="risk-side">
                            <div className="side-title risk" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                              <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                <AlertOctagon size={14} /> Risk Detail
                              </span>
                              <span className={`severity-badge severity-${activeImpact.toLowerCase()}`}>
                                {activeImpact} Impact
                              </span>
                            </div>
                            <div className="report-body-text" style={{ fontSize: '0.9rem', lineHeight: '1.45' }}>
                              {renderMarkdown(pair.risk)}
                            </div>
                            
                            {/* Interactive Impact Pills */}
                            <div style={{ marginTop: '16px', paddingTop: '12px', borderTop: '1px solid rgba(15, 23, 42, 0.04)' }}>
                              <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', marginBottom: '6px' }}>Impact Assessment</div>
                              <div className="impact-pills">
                                {['Low', 'Medium', 'High'].map(level => (
                                  <button
                                    key={level}
                                    type="button"
                                    className={`impact-pill ${level} ${activeImpact === level ? 'active' : ''}`}
                                    onClick={() => setRiskImpacts(prev => ({ ...prev, [idx]: level }))}
                                  >
                                    {level}
                                  </button>
                                ))}
                              </div>
                            </div>
                          </div>
                          
                          <div className="mitigation-side" style={{ display: 'flex', flexDirection: 'column' }}>
                            <div className="side-title mitigation">
                              <Shield size={14} /> Mitigation Strategy
                            </div>
                            <div className="report-body-text" style={{ fontSize: '0.9rem', lineHeight: '1.45', flexGrow: 1 }}>
                              {renderMarkdown(pair.mitigation)}
                            </div>
                            
                            {/* Interactive Mitigated Checkbox */}
                            <div style={{ marginTop: '16px', paddingTop: '12px', borderTop: '1px solid rgba(15, 23, 42, 0.04)' }} className="card-actions-row">
                              <label className={`interactive-checkbox ${isMitigated ? 'checked' : ''}`}>
                                <input 
                                  type="checkbox" 
                                  checked={isMitigated} 
                                  onChange={() => {
                                    setMitigatedRisks(prev => {
                                      const next = new Set(prev);
                                      if (next.has(idx)) next.delete(idx);
                                      else next.add(idx);
                                      return next;
                                    });
                                  }} 
                                />
                                <span>Mark as Mitigated</span>
                              </label>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                    
                    {parseRisksAndMitigations(report.risks_and_mitigations).length === 0 && (
                      <div className="report-body-text">{renderMarkdown(report.risks_and_mitigations)}</div>
                    )}
                  </div>
                </div>
              )}

            </div>
          </div>
        )}
      </div>

      {/* Floating AI Assistant Drawer */}
      {report && (
        <>
          <button className="chat-trigger-btn" onClick={() => setChatDrawerOpen(true)}>
            <img src={`${API_BASE}/api/mascot`} className="chat-trigger-icon" alt="Ask AI Icon" onError={(e) => {e.target.src='https://cdn-icons-png.flaticon.com/512/4712/4712035.png'}} />
            <span className="chat-trigger-text">Ask AI</span>
          </button>

          <div className={`chat-drawer ${chatDrawerOpen ? 'open' : ''}`}>
            <div className="chat-header">
              <div className="chat-header-title">
                <MessageSquare size={18} color="#5F3BEE" /> AI Architect Assistant
              </div>
              <button className="chat-close-btn" onClick={() => setChatDrawerOpen(false)}>
                <X size={18} />
              </button>
            </div>

            <div className="chat-messages">
              <div className="chat-bubble ai">
                Hello! I am your Database Architect assistant. I've analyzed your database schema and compiled the reports. Ask me any follow-up questions, request specific SQL queries, or ask how to implement these optimizations.
              </div>

              {chatHistory.map((msg, idx) => (
                <div key={idx} className={`chat-bubble ${msg.role}`}>
                  {renderMarkdown(msg.content)}
                </div>
              ))}

              {chatLoading && (
                <div className="chat-bubble ai pipeline-step running" style={{ display: 'inline-flex', alignItems: 'center' }}>
                  Architect is thinking...
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            <div className="chat-input-area">
              <form onSubmit={handleSendChat} className="chat-input-wrapper">
                <input
                  type="text"
                  placeholder="Ask a question..."
                  className="chat-input"
                  value={chatQuestion}
                  onChange={(e) => setChatQuestion(e.target.value)}
                  disabled={chatLoading}
                />
                <button type="submit" className="chat-send-btn" disabled={chatLoading || !chatQuestion.trim()}>
                  <Send size={14} />
                </button>
              </form>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
