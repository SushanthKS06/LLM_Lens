/* dashboard/src/components/Sidebar.tsx */
/* Sidebar navigation component */
/* Dependencies: react, react-router-dom, lucide-react */

import { NavLink } from 'react-router-dom'
import { LayoutDashboard, GitBranch, Bell, FileText } from 'lucide-react'

const navItems = [
  { path: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { path: '/clusters', icon: GitBranch, label: 'Clusters' },
  { path: '/alerts', icon: Bell, label: 'Alerts' },
  { path: '/prompts', icon: FileText, label: 'Prompts' },
]

export default function Sidebar() {
  return (
    <aside className="w-64 bg-white border-r border-gray-200">
      <div className="p-6">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center">
            <span className="text-white font-bold">L</span>
          </div>
          <span className="text-xl font-bold text-gray-900">LLM Lens</span>
        </div>
      </div>
      <nav className="px-4">
        {navItems.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            className={({ isActive }) =>
              `flex items-center gap-3 px-4 py-3 rounded-lg mb-1 transition-colors ${
                isActive
                  ? 'bg-blue-50 text-blue-600'
                  : 'text-gray-600 hover:bg-gray-100'
              }`
            }
          >
            <item.icon className="w-5 h-5" />
            <span className="font-medium">{item.label}</span>
          </NavLink>
        ))}
      </nav>
    </aside>
  )
}
