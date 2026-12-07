"""Statistiques."""
from datetime import date, timedelta

from flask import Blueprint, g
from sqlalchemy import select, func, String

from ..constants import (EVENT_CONNEXION, EVENT_CONSULTATION, EVENT_TELECHARGEMENT, RESSOURCE_ANIMATION,
                         RESSOURCE_OUTIL, Statut)
from ..models import Animation, Media, OutilFacilitateur, EvenementUsage
from .. import services as svc

bp = Blueprint('stats', __name__)


def usage_stats(dates):
    """Connexions mensuelles et classements des animations et outils les plus consultés/téléchargés."""
    month = func.date_trunc('month', EvenementUsage.date) if g.db.bind.dialect.name == 'postgresql' \
        else func.strftime('%Y-%m-01', EvenementUsage.date)
    rows = g.db.execute(select(month, func.count()).where(EvenementUsage.type == EVENT_CONNEXION).group_by(month))
    per_month = {str(row[0])[:7]: row[1] for row in rows}
    result = {'connexions': [per_month.get(day.isoformat()[:7], 0) for day in dates]}
    models = {RESSOURCE_ANIMATION: (Animation, Animation.titre), RESSOURCE_OUTIL: (OutilFacilitateur, OutilFacilitateur.nom)}
    for resource, (model, label) in models.items():
        for kind, name in ((EVENT_CONSULTATION, 'consultes'), (EVENT_TELECHARGEMENT, 'telecharges')):
            total = func.count(EvenementUsage.id)
            query = (select(model.id, label, total)
                     .join(EvenementUsage, (EvenementUsage.ressource == resource)
                           & (EvenementUsage.ressource_id == func.cast(model.id, String(40)))
                           & (EvenementUsage.type == kind)))
            if resource == RESSOURCE_ANIMATION:
                query = query.where(svc.visible_animations())
            query = query.group_by(model.id, label).order_by(total.desc(), label).limit(10)
            result[f'top_{resource}_{name}'] = [{'id': row[0], 'titre': row[1], 'total': row[2]}
                                                for row in g.db.execute(query)]
    return result


@bp.get('/stats')
def stats():
    dates = []
    day = date.today()
    while day > date(2022, 5, 1):
        dates.append(day)
        day = day.replace(day=1) - timedelta(days=1)
    dates.reverse()
    anims = list(g.db.scalars(select(Animation).where(svc.visible_animations())))
    medias = list(g.db.scalars(select(Media)))
    outils = list(g.db.scalars(select(OutilFacilitateur)))
    def counts(items):
        return [sum(item.date_modif is not None and item.date_modif <= day for item in items) for day in dates]
    return {'dates': [day.isoformat() for day in dates], 'y_anim_all': counts(anims),
            'y_anim_valid': counts([item for item in anims if item.statut == Statut.VALIDEE]),
            'y_anim_unvalid': counts([item for item in anims if item.statut != Statut.VALIDEE]),
            'y_mat_peda': counts(medias),
            'y_outil': counts(outils), **usage_stats(dates)}
