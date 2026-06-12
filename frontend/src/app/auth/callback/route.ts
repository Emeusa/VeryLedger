import { NextRequest, NextResponse } from 'next/server'
import { safeRelativeRedirect } from '@/lib/security/redirect'
import { createRouteClient } from '@/lib/supabase/route'

export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get('code')
  const next = safeRelativeRedirect(request.nextUrl.searchParams.get('next'))

  if (!code) {
    return NextResponse.redirect(new URL('/login?error=oauth', request.url))
  }

  const { supabase, applyCookies } = createRouteClient(request)
  const { error } = await supabase.auth.exchangeCodeForSession(code)

  if (error) {
    return NextResponse.redirect(new URL('/login?error=oauth', request.url))
  }

  return applyCookies(NextResponse.redirect(new URL(next, request.url)))
}
