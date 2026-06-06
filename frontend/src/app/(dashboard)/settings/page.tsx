export default function SettingsPage() {
  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-slate-500">Settings</p>
        <h1 className="mt-2 text-2xl font-bold text-slate-900">Profile and preferences</h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-600">
          Account settings will be connected after the core statement upload and
          report flows are complete.
        </p>
      </div>

      <div className="card p-6">
        <h2 className="text-lg font-semibold text-slate-900">Settings pending</h2>
        <p className="mt-2 text-sm text-slate-600">
          This route is intentionally minimal for now so the dashboard app remains
          buildable while profile, notification, and billing controls are added.
        </p>
      </div>
    </div>
  )
}
