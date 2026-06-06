'use client'

import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm, useWatch } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import {
  CLIENT_ACCOUNT_COLOURS,
  CLIENT_BUSINESS_TYPES,
  clientAccountsApi,
  type ClientAccount,
  type CreateClientAccountPayload,
} from '@/lib/api/statements'
import { cn } from '@/lib/utils/classNames'

const NO_BUSINESS_TYPE = 'not_specified'

const schema = z.object({
  name: z.string().trim().min(1, 'Name is required').max(255, 'Name must be 255 characters or less'),
  description: z.string().trim().optional(),
  colour: z.enum(CLIENT_ACCOUNT_COLOURS),
  business_type: z.string().optional(),
  contact_name: z.string().trim().optional(),
  contact_phone: z.string().trim().optional(),
  cac_number: z.string().trim().optional(),
  notes: z.string().trim().optional(),
})

type FormData = z.infer<typeof schema>
type ClientAccountColour = typeof CLIENT_ACCOUNT_COLOURS[number]

const BUSINESS_TYPE_LABELS: Record<string, string> = {
  retail: 'Retail',
  service: 'Service',
  manufacturing: 'Manufacturing',
  hospitality: 'Hospitality',
  agriculture: 'Agriculture',
  technology: 'Technology',
  healthcare: 'Healthcare',
  education: 'Education',
  construction: 'Construction',
  logistics: 'Logistics',
  other: 'Other',
}

interface ClientAccountModalProps {
  open: boolean
  onClose: () => void
  existingAccount?: ClientAccount
  onSuccess?: (account: ClientAccount) => void
}

function compactPayload(data: FormData): CreateClientAccountPayload {
  return {
    name: data.name,
    colour: data.colour,
    ...(data.description ? { description: data.description } : {}),
    ...(data.business_type ? { business_type: data.business_type } : {}),
    ...(data.contact_name ? { contact_name: data.contact_name } : {}),
    ...(data.contact_phone ? { contact_phone: data.contact_phone } : {}),
    ...(data.cac_number ? { cac_number: data.cac_number } : {}),
    ...(data.notes ? { notes: data.notes } : {}),
  }
}

function accountColour(value: string | null | undefined): ClientAccountColour {
  return CLIENT_ACCOUNT_COLOURS.includes(value as ClientAccountColour)
    ? value as ClientAccountColour
    : '#3b82f6'
}

export function ClientAccountModal({
  open,
  onClose,
  existingAccount,
  onSuccess,
}: ClientAccountModalProps) {
  const queryClient = useQueryClient()
  const isEditing = Boolean(existingAccount)

  const {
    register,
    control,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: existingAccount?.name ?? '',
      description: existingAccount?.description ?? '',
      colour: accountColour(existingAccount?.colour),
      business_type: existingAccount?.business_type ?? '',
      contact_name: existingAccount?.contact_name ?? '',
      contact_phone: existingAccount?.contact_phone ?? '',
      cac_number: existingAccount?.cac_number ?? '',
      notes: existingAccount?.notes ?? '',
    },
  })

  const selectedColour = useWatch({ control, name: 'colour' })
  const selectedBusinessType = useWatch({ control, name: 'business_type' })

  const mutation = useMutation({
    mutationFn: (data: FormData) => {
      const payload = compactPayload(data)
      return isEditing
        ? clientAccountsApi.update(existingAccount!.id, payload)
        : clientAccountsApi.create(payload)
    },
    onSuccess: (account) => {
      queryClient.invalidateQueries({ queryKey: ['client-accounts'] })
      toast.success(isEditing ? 'Client account updated' : 'Client account created', {
        description: `"${account.name}" is ready.`,
      })
      onSuccess?.(account)
      onClose()
    },
    onError: (error) => {
      toast.error(error instanceof Error ? error.message : 'Something went wrong. Please try again.')
    },
  })

  const onSubmit = handleSubmit((data) => mutation.mutate(data))

  return (
    <Dialog open={open} onOpenChange={(nextOpen) => {
      if (!nextOpen && !mutation.isPending) onClose()
    }}>
      <DialogContent className="max-h-[calc(100vh-2rem)] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{isEditing ? 'Edit client account' : 'New client account'}</DialogTitle>
          <DialogDescription>
            {isEditing
              ? 'Update the details for this client folder.'
              : 'Create a client folder to keep related statement reports together.'}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={onSubmit} className="space-y-5">
          <div className="space-y-1.5">
            <Label htmlFor="client-account-name">
              Client name <span className="text-destructive">*</span>
            </Label>
            <Input
              id="client-account-name"
              placeholder="Adewale Trading Co."
              aria-invalid={Boolean(errors.name)}
              {...register('name')}
            />
            {errors.name && (
              <p className="text-xs text-destructive">{errors.name.message}</p>
            )}
          </div>

          <div className="space-y-2">
            <Label>Colour</Label>
            <div className="flex flex-wrap gap-2">
              {CLIENT_ACCOUNT_COLOURS.map((colour) => (
                <button
                  key={colour}
                  type="button"
                  aria-label={`Select ${colour}`}
                  onClick={() => setValue('colour', colour, { shouldDirty: true, shouldValidate: true })}
                  className={cn(
                    'size-7 rounded-md border transition',
                    selectedColour === colour
                      ? 'border-slate-950 ring-2 ring-slate-200'
                      : 'border-slate-200 hover:border-slate-400'
                  )}
                  style={{ backgroundColor: colour }}
                />
              ))}
            </div>
          </div>

          <div className="space-y-1.5">
            <Label>Business type</Label>
            <Select
              value={selectedBusinessType || NO_BUSINESS_TYPE}
              onValueChange={(value) => {
                const nextBusinessType = value && value !== NO_BUSINESS_TYPE ? value : ''
                setValue('business_type', nextBusinessType, {
                  shouldDirty: true,
                  shouldValidate: true,
                })
              }}
            >
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Select business type" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NO_BUSINESS_TYPE}>Not specified</SelectItem>
                {CLIENT_BUSINESS_TYPES.map((type) => (
                  <SelectItem key={type} value={type}>
                    {BUSINESS_TYPE_LABELS[type]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="client-contact-name">Contact name</Label>
              <Input
                id="client-contact-name"
                placeholder="Adewale Johnson"
                {...register('contact_name')}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="client-contact-phone">Phone number</Label>
              <Input
                id="client-contact-phone"
                placeholder="08012345678"
                {...register('contact_phone')}
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="client-cac-number">CAC registration number</Label>
            <Input
              id="client-cac-number"
              placeholder="RC123456"
              {...register('cac_number')}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="client-description">Description</Label>
            <Textarea
              id="client-description"
              rows={2}
              placeholder="Brief context for this client."
              {...register('description')}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="client-notes">Notes</Label>
            <Textarea
              id="client-notes"
              rows={3}
              placeholder="Internal notes, reminders, or filing details."
              {...register('notes')}
            />
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" disabled={mutation.isPending} onClick={onClose}>
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={mutation.isPending}
              style={{ backgroundColor: selectedColour }}
              className="text-white hover:opacity-90"
            >
              {mutation.isPending
                ? isEditing ? 'Saving...' : 'Creating...'
                : isEditing ? 'Save changes' : 'Create client account'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
