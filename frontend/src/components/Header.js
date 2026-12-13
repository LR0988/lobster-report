import React, { useState, useEffect } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { getCurrentUser, removeAuthToken, removeCurrentUser } from '../api';

const Header = () => {
  const [user, setUser] = useState(getCurrentUser());
  const navigate = useNavigate();
  const location = useLocation();

  const syncUser = () => {
    setUser(getCurrentUser());
  };

  useEffect(() => {
    syncUser();
    window.addEventListener('authChange', syncUser);
    window.addEventListener('storage', syncUser);
    return () => {
      window.removeEventListener('authChange', syncUser);
      window.removeEventListener('storage', syncUser);
    };
  }, []);

  // 主指揮中心 `/` 由 Terminal Sidebar + Sticky Top Bar 統一渲染，不重複顯示頂部導航列
  if (location.pathname === '/' && user) {
    return null;
  }

  const handleLogout = () => {
    removeAuthToken();
    removeCurrentUser();
    syncUser();
    navigate('/login');
  };

  return (
    <header className="forum-header" style={{ background: '#0F172A', borderBottom: '1px solid rgba(148,163,184,0.14)' }}>
      <div className="header-brand-container">
        <Link to="/" className="brand-logo-link">
          <span className="brand-icon">🦐</span>
          <span className="brand-name">蝦報量化 Lobster Quant</span>
        </Link>
        <div className="user-nav-status">
          {user ? (
            <div className="user-profile-badge">
              <span className="user-avatar">👤</span>
              <span className="user-greeting">
                <strong>{user.username}</strong>
                <span className="user-role-tag">{user.role}</span>
              </span>
              <button onClick={handleLogout} className="btn-logout">
                登出
              </button>
            </div>
          ) : (
            <Link to="/login" className="btn-login-header">
              🔐 登入
            </Link>
          )}
        </div>
      </div>
      <nav className="main-nav">
        <ul className="nav-list">
          <li><Link to="/">📊 今日決策總控台</Link></li>
          <li><Link to="/users">👥 使用者權限管理</Link></li>
          {!user && <li><Link to="/login" className="nav-highlight">🔐 登入系統</Link></li>}
        </ul>
      </nav>
    </header>
  );
};

export default Header;
