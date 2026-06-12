"use client"

import { useTheme } from "next-themes"
import { Toaster as Sonner, type ToasterProps } from "sonner"
import { CircleCheckIcon, InfoIcon, TriangleAlertIcon, OctagonXIcon, Loader2Icon } from "lucide-react"

const Toaster = ({ ...props }: ToasterProps) => {
  const { theme = "system" } = useTheme()

  return (
    <Sonner
      theme={theme as ToasterProps["theme"]}
      className="toaster group"
      position="top-right"
      expand={false}
      visibleToasts={4}
      gap={10}
      offset={16}
      icons={{
        success: (
          <CircleCheckIcon className="size-4" />
        ),
        info: (
          <InfoIcon className="size-4" />
        ),
        warning: (
          <TriangleAlertIcon className="size-4" />
        ),
        error: (
          <OctagonXIcon className="size-4" />
        ),
        loading: (
          <Loader2Icon className="size-4 animate-spin" />
        ),
      }}
      style={
        {
          "--normal-bg": "var(--popover)",
          "--normal-text": "var(--popover-foreground)",
          "--normal-border": "var(--border)",
          "--border-radius": "var(--radius)",
          "--success-bg": "#064e3b",
          "--success-text": "#ecfdf5",
          "--success-border": "#047857",
          "--error-bg": "#7f1d1d",
          "--error-text": "#fef2f2",
          "--error-border": "#dc2626",
          "--warning-bg": "#78350f",
          "--warning-text": "#fffbeb",
          "--warning-border": "#d97706",
          "--info-bg": "#1e3a8a",
          "--info-text": "#eff6ff",
          "--info-border": "#2563eb",
        } as React.CSSProperties
      }
      toastOptions={{
        classNames: {
          toast: [
            "cn-toast !rounded-lg !border !bg-slate-950 !text-white !shadow-2xl",
            "!ring-1 !ring-slate-900/10",
            "data-[type=success]:!border-emerald-700 data-[type=success]:!bg-emerald-950",
            "data-[type=error]:!border-red-700 data-[type=error]:!bg-red-950",
            "data-[type=warning]:!border-amber-600 data-[type=warning]:!bg-amber-950",
            "data-[type=info]:!border-blue-700 data-[type=info]:!bg-blue-950",
            "data-[type=loading]:!border-slate-700 data-[type=loading]:!bg-slate-950",
          ].join(" "),
          title: "!text-sm !font-semibold !text-white",
          description: "!text-sm !text-slate-200",
          icon: "!text-white",
        },
      }}
      {...props}
    />
  )
}

export { Toaster }
