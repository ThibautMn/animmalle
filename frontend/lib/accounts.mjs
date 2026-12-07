export const ROLES = [
  ['administrateur', 'Administrateur'],
  ['animateur', 'Animateur'],
  ['visiteur', 'Visiteur']
]

export const roleLabel = (role) =>
  ROLES.find(([value]) => value === role)?.[1] || role

export const isEmail = (value) =>
  /^[^@\s,;:<>()"\\]+@[^@\s,;:<>()"\\]+\.[^@\s,;:<>()"\\]+$/.test(
    String(value).trim()
  )

// Message affiché après un envoi de lien de mot de passe.
export function mailNotice(status, email) {
  if (status === 'sent')
    return { ok: true, text: `Un message a été envoyé à ${email}.` }
  const reason =
    status === 'disabled'
      ? 'l’envoi de mails est désactivé'
      : 'l’envoi du mail a échoué'
  return { ok: false, text: `Aucun message envoyé à ${email} : ${reason}.` }
}
