/**
 * Indique si la session donne accès à l'administration (administrateur ou droit sur le thésaurus).
 * Ce droit sert l'ergonomie (pas de formulaire vide ni d'appel inutile) : l'API refuse de toute façon les écritures non autorisées. Il n'est jamais déduit d'une adresse, d'un paramètre ou du sessionStorage.
 *
 * @param {object | null} session - Session renvoyée par le serveur.
 * @returns {boolean} Vrai si l'administration est accessible.
 */
export const canAdminister = (session) =>
  Boolean(
    session &&
    (session.is_admin === true || session.can_edit_thesaurus === true)
  )
