import { Suspense } from 'react'
import { RegisterForm } from '@/components/auth/RegisterForm'
import type { Metadata } from 'next'
import { Check } from 'lucide-react'
import { BrandLogo } from '@/components/layout/BrandLogo'

export const metadata: Metadata = { title: 'Create Account' }

const features = [
  'Works with OPay, PalmPay, Access Bank and more',
  'Instant income and expense breakdown',
  'Statement deleted after analysis',
  'Cash flow report in under 2 minutes',
]

export default function RegisterPage() {
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-2">
      <div className="hidden lg:flex lg:flex-col bg-slate-900 p-12 text-white">
        <BrandLogo className="mb-auto rounded-xl bg-white px-3 py-2" imageClassName="w-40" />

        <div className="my-auto">
          <h2 className="text-3xl font-bold mb-8 leading-tight text-white">
            Financial clarity for every Nigerian
          </h2>
          {features.map((item) => (
            <div key={item} className="flex items-center gap-3 mb-4">
              <Check className="w-4 h-4 text-brand-500 flex-shrink-0" />
              <span className="text-slate-300 text-sm">{item}</span>
            </div>
          ))}
        </div>

        <p className="text-slate-500 text-xs">Made for Nigerian businesses</p>
      </div>

      <div className="flex min-h-screen items-center justify-center bg-white px-6 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-8">
            <h1 className="text-2xl font-bold text-slate-900">Create account</h1>
            <p className="text-slate-500 mt-2 text-sm">Start analyzing statements in minutes.</p>
          </div>
          <Suspense fallback={null}>
            <RegisterForm />
          </Suspense>
          <p className="text-center text-sm text-slate-500 mt-6">
            Already have an account?{' '}
            <a href="/login" className="text-brand-600 hover:underline font-medium">
              Sign in
            </a>
          </p>
        </div>
      </div>
    </div>
  )
}
