// Rôles des comptes : [valeur technique, libellé affiché].
export const ROLES = [
  ['administrateur', 'Administrateur'],
  ['animateur', 'Animateur'],
  ['visiteur', 'Visiteur']
]

/**
 * Donne le libellé affiché d'un rôle.
 *
 * @param {string} role - Valeur technique du rôle.
 * @returns {string} Le libellé, ou la valeur elle-même si le rôle est inconnu.
 */
export const roleLabel = (role) =>
  ROLES.find(([value]) => value === role)?.[1] || role

/**
 * Vérifie grossièrement qu'une saisie a la forme d'une adresse e-mail.
 *
 * @param {string} value - Saisie à contrôler.
 * @returns {boolean} Vrai si la forme est plausible.
 */
export const isEmail = (value) =>
  /^[^@\s,;:<>()"\\]+@[^@\s,;:<>()"\\]+\.[^@\s,;:<>()"\\]+$/.test(
    String(value).trim()
  )

/**
 * Construit le message affiché après l'envoi d'un lien de mot de passe.
 *
 * @param {string} status - Résultat renvoyé par l'API : 'sent', 'disabled' ou un échec.
 * @param {string} email - Adresse destinataire.
 * @returns {{ ok: boolean, text: string }} Réussite et texte à afficher.
 */
export function mailNotice(status, email) {
  if (status === 'sent')
    return { ok: true, text: `Un message a été envoyé à ${email}.` }
  const reason =
    status === 'disabled'
      ? 'l’envoi de mails est désactivé'
      : 'l’envoi du mail a échoué'
  return { ok: false, text: `Aucun message envoyé à ${email} : ${reason}.` }
}
