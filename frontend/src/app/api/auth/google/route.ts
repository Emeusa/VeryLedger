import { NextRequest, NextResponse } from 'next/server'
import { checkRateLimit, rateLimitResponse } from '@/lib/security/rateLimit'
import { safeRelativeRedirect } from '@/lib/security/redirect'
import { createRouteClient } from '@/lib/supabase/route'

function siteOrigin(request: NextRequest) {
  return (
    process.env.NEXT_PUBLIC_SITE_URL ||
    process.env.NEXT_PUBLIC_APP_URL ||
    request.nextUrl.origin
  )
}

export async function GET(request: NextRequest) {
  const redirect = safeRelativeRedirect(
    request.nextUrl.searchParams.get('redirect')
  )

  const limit = await checkRateLimit(request, {
    action: 'oauth-google',
    subject: redirect,
    limit: 10,
    windowSeconds: 60,
  })

  if (!limit.allowed) {
    return rateLimitResponse(limit)
  }

  const origin = siteOrigin(request)
  const callbackUrl = new URL('/auth/callback', origin)
  callbackUrl.searchParams.set('next', redirect)

  const { supabase, applyCookies } = createRouteClient(request)
  const { data, error } = await supabase.auth.signInWithOAuth({
    provider: 'google',
    options: {
      redirectTo: callbackUrl.toString(),
    },
  })

  if (error || !data.url) {
    return NextResponse.redirect(new URL('/login?error=oauth', origin))
  }

  return applyCookies(NextResponse.redirect(data.url))
}
