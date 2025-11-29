from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

# -------------------- USER --------------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    role = db.Column(db.String(20), default='utilisateur')
    department = db.Column(db.String(100))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relations
    directions_managees = db.relationship('Direction', back_populates='responsable', lazy=True)
    services_managees = db.relationship('Service', back_populates='responsable', lazy=True)
    processus_geres = db.relationship('Processus', back_populates='responsable', lazy=True)
    
    # CORRECTION: Relations avec EvaluationRisque - utilise evaluateur_final_id au lieu de evaluateur_id
    evaluations_faites = db.relationship('EvaluationRisque', back_populates='evaluateur_final',
                                        foreign_keys='EvaluationRisque.evaluateur_final_id', lazy=True)
    
    validations_faites = db.relationship('EvaluationRisque', back_populates='validateur',
                                        foreign_keys='EvaluationRisque.validateur_id', lazy=True)
    
    pre_evaluations_faites = db.relationship('EvaluationRisque', back_populates='referent_pre_evaluation',
                                            foreign_keys='EvaluationRisque.referent_pre_evaluation_id', lazy=True)
    
    cartographies_crees = db.relationship('Cartographie', back_populates='createur',
                                         foreign_keys='Cartographie.created_by', lazy=True)
    risques_crees = db.relationship('Risque', back_populates='createur',
                                   foreign_keys='Risque.created_by', lazy=True)
    risques_archives = db.relationship('Risque', back_populates='archive_user',
                                       foreign_keys='Risque.archived_by', lazy=True)
    
    # CORRECTION: Relations KRI avec foreign_keys explicites
    kris_geres = db.relationship('KRI', back_populates='responsable_mesure', 
                                foreign_keys='KRI.responsable_mesure_id', lazy=True)
    
    kris_crees = db.relationship('KRI', back_populates='createur',
                                foreign_keys='KRI.created_by', lazy=True)
    
    kris_archives = db.relationship('KRI', back_populates='archive_par',
                                   foreign_keys='KRI.archived_by', lazy=True)
    
    mesures_prises = db.relationship('MesureKRI', back_populates='createur', lazy=True)
    veilles_crees = db.relationship('VeilleReglementaire', back_populates='createur', lazy=True)
    actions_conformite = db.relationship('ActionConformite', back_populates='responsable', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

# -------------------- DIRECTION --------------------
class Direction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    responsable = db.relationship('User', back_populates='directions_managees')
    services = db.relationship('Service', back_populates='direction', lazy=True)
    cartographies = db.relationship('Cartographie', back_populates='direction', lazy=True)
    processus = db.relationship('Processus', back_populates='direction', lazy=True)

# -------------------- SERVICE --------------------
class Service(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    direction_id = db.Column(db.Integer, db.ForeignKey('direction.id'))
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    direction = db.relationship('Direction', back_populates='services')
    responsable = db.relationship('User', back_populates='services_managees')
    processus = db.relationship('Processus', back_populates='service', lazy=True)
    cartographies = db.relationship('Cartographie', back_populates='service', lazy=True)

# -------------------- CARTOGRAPHIE --------------------
class Cartographie(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    direction_id = db.Column(db.Integer, db.ForeignKey('direction.id'))
    service_id = db.Column(db.Integer, db.ForeignKey('service.id'))
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    direction = db.relationship('Direction', back_populates='cartographies')
    service = db.relationship('Service', back_populates='cartographies')
    createur = db.relationship('User', back_populates='cartographies_crees', foreign_keys=[created_by])
    risques = db.relationship('Risque', back_populates='cartographie', lazy=True)

# -------------------- RISQUE --------------------
class Risque(db.Model):
    __tablename__ = 'risques'
    id = db.Column(db.Integer, primary_key=True)
    cartographie_id = db.Column(db.Integer, db.ForeignKey('cartographie.id'))
    reference = db.Column(db.String(50), unique=True, nullable=False)
    intitule = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text)
    processus_concerne = db.Column(db.String(200))
    categorie = db.Column(db.String(100))
    type_risque = db.Column(db.String(100))
    cause_racine = db.Column(db.Text)
    consequences = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_archived = db.Column(db.Boolean, default=False)
    archived_at = db.Column(db.DateTime)
    archived_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    archive_reason = db.Column(db.Text)

    cartographie = db.relationship('Cartographie', back_populates='risques')
    createur = db.relationship('User', foreign_keys=[created_by], back_populates='risques_crees')
    archive_user = db.relationship('User', foreign_keys=[archived_by], back_populates='risques_archives')
    evaluations = db.relationship('EvaluationRisque', back_populates='risque', lazy=True)
    
    # CORRECTION: Relation KRI avec primaryjoin explicite
    kri = db.relationship('KRI', back_populates='risque', uselist=False, lazy=True,
                         primaryjoin='Risque.id == KRI.risque_id')

# -------------------- EVALUATION RISQUE (CORRIGÉ) --------------------
# -------------------- EVALUATION RISQUE (CORRIGÉ) --------------------
class EvaluationRisque(db.Model):
    __tablename__ = 'evaluations_risque'
    
    id = db.Column(db.Integer, primary_key=True)
    risque_id = db.Column(db.Integer, db.ForeignKey('risques.id'), nullable=False)
    
    # Phase 1 - Pré-évaluation
    referent_pre_evaluation_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    date_pre_evaluation = db.Column(db.DateTime)
    impact_pre = db.Column(db.Integer)
    probabilite_pre = db.Column(db.Integer)
    niveau_maitrise_pre = db.Column(db.Integer)
    commentaire_pre_evaluation = db.Column(db.Text)
    
    # Phase 2 - Validation  
    validateur_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    date_validation = db.Column(db.DateTime)
    statut_validation = db.Column(db.String(20), default='en_attente')
    impact_val = db.Column(db.Integer)
    probabilite_val = db.Column(db.Integer)
    niveau_maitrise_val = db.Column(db.Integer)  # AJOUTÉ
    commentaire_validation = db.Column(db.Text)
    
    # Phase 3 - Confirmation
    evaluateur_final_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    date_confirmation = db.Column(db.DateTime)
    impact_conf = db.Column(db.Integer)
    probabilite_conf = db.Column(db.Integer)
    niveau_maitrise_conf = db.Column(db.Integer)  # AJOUTÉ
    commentaire_confirmation = db.Column(db.Text)
    
    # Informations de campagne
    campagne_nom = db.Column(db.String(200))
    campagne_date_debut = db.Column(db.Date)
    campagne_date_fin = db.Column(db.Date)
    campagne_objectif = db.Column(db.Text)
    
    # Résultats finaux
    score_risque = db.Column(db.Integer)
    niveau_risque = db.Column(db.String(20))
    type_evaluation = db.Column(db.String(50), default='pre_evaluation')
    
    # Audit
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relations
    risque = db.relationship('Risque', back_populates='evaluations')
    referent_pre_evaluation = db.relationship('User', foreign_keys=[referent_pre_evaluation_id])
    validateur = db.relationship('User', foreign_keys=[validateur_id])
    evaluateur_final = db.relationship('User', foreign_keys=[evaluateur_final_id])
    createur = db.relationship('User', foreign_keys=[created_by])

    def __repr__(self):
        return f'<EvaluationRisque {self.id} pour risque {self.risque_id}>'

# -------------------- KRI (CORRIGÉ) --------------------
class KRI(db.Model):
    __tablename__ = 'kri'
    
    id = db.Column(db.Integer, primary_key=True)
    risque_id = db.Column(db.Integer, db.ForeignKey('risques.id'))
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    formule_calcul = db.Column(db.String(300))
    unite_mesure = db.Column(db.String(50))
    seuil_alerte = db.Column(db.Float)
    seuil_critique = db.Column(db.Float)
    frequence_mesure = db.Column(db.String(50))
    responsable_mesure_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # NOUVELLES COLONNES POUR L'ARCHIVAGE
    est_actif = db.Column(db.Boolean, default=True)
    archived_at = db.Column(db.DateTime)
    archived_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))

    # Relations
    risque = db.relationship('Risque', back_populates='kri')
    responsable_mesure = db.relationship('User', foreign_keys=[responsable_mesure_id], back_populates='kris_geres')
    createur = db.relationship('User', foreign_keys=[created_by], back_populates='kris_crees')
    archive_par = db.relationship('User', foreign_keys=[archived_by])
    mesures = db.relationship('MesureKRI', back_populates='kri', lazy=True, cascade='all, delete-orphan')

    def __repr__(self):
        return f'<KRI {self.nom}>'

    def to_dict(self):
        return {
            'id': self.id,
            'risque_id': self.risque_id,
            'nom': self.nom,
            'description': self.description,
            'formule_calcul': self.formule_calcul,
            'unite_mesure': self.unite_mesure,
            'seuil_alerte': self.seuil_alerte,
            'seuil_critique': self.seuil_critique,
            'frequence_mesure': self.frequence_mesure,
            'responsable_mesure_id': self.responsable_mesure_id,
            'est_actif': self.est_actif,
            'archived_at': self.archived_at.isoformat() if self.archived_at else None,
            'archived_by': self.archived_by,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'created_by': self.created_by
        }

    def archiver(self, user_id):
        """Archiver le KRI"""
        self.est_actif = False
        self.archived_at = datetime.utcnow()
        self.archived_by = user_id
        self.updated_at = datetime.utcnow()

    def restaurer(self):
        """Restaurer le KRI"""
        self.est_actif = True
        self.archived_at = None
        self.archived_by = None
        self.updated_at = datetime.utcnow()

    def get_derniere_mesure(self):
        """Obtenir la dernière mesure du KRI"""
        if self.mesures:
            return max(self.mesures, key=lambda x: x.date_mesure)
        return None

    def get_statistiques(self):
        """Obtenir les statistiques du KRI"""
        if not self.mesures:
            return None
            
        valeurs = [m.valeur for m in self.mesures]
        return {
            'moyenne': sum(valeurs) / len(valeurs),
            'min': min(valeurs),
            'max': max(valeurs),
            'nb_mesures': len(valeurs),
            'derniere_valeur': valeurs[-1] if valeurs else None
        }

    @classmethod
    def get_actifs(cls):
        """Obtenir tous les KRI actifs"""
        return cls.query.filter_by(est_actif=True).all()

    @classmethod
    def get_archives(cls):
        """Obtenir tous les KRI archivés"""
        return cls.query.filter_by(est_actif=False).all()

    @classmethod
    def get_par_risque(cls, risque_id):
        """Obtenir les KRI d'un risque spécifique"""
        return cls.query.filter_by(risque_id=risque_id, est_actif=True).all()

# -------------------- MESURE KRI --------------------
class MesureKRI(db.Model):
    __tablename__ = 'mesure_kri'
    
    id = db.Column(db.Integer, primary_key=True)
    kri_id = db.Column(db.Integer, db.ForeignKey('kri.id'))
    valeur = db.Column(db.Float, nullable=False)
    date_mesure = db.Column(db.DateTime, nullable=False)
    commentaire = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    kri = db.relationship('KRI', back_populates='mesures')
    createur = db.relationship('User', back_populates='mesures_prises', foreign_keys=[created_by])

# -------------------- SOUS-ETAPE PROCESSUS --------------------
class SousEtapeProcessus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    etape_id = db.Column(db.Integer, db.ForeignKey('etape_processus.id'))
    ordre = db.Column(db.Integer, nullable=False)
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    duree_estimee = db.Column(db.String(50))
    inputs = db.Column(db.Text)
    outputs = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    etape = db.relationship('EtapeProcessus', back_populates='sous_etapes')
    responsable = db.relationship('User', backref='sous_etapes_gerees')

# -------------------- LIEN PROCESSUS --------------------
class LienProcessus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    processus_id = db.Column(db.Integer, db.ForeignKey('processus.id'))
    etape_source_id = db.Column(db.Integer, db.ForeignKey('etape_processus.id'))
    etape_cible_id = db.Column(db.Integer, db.ForeignKey('etape_processus.id'))
    type_lien = db.Column(db.String(50), default='sequence')
    label = db.Column(db.String(100))
    position_x = db.Column(db.Float)
    position_y = db.Column(db.Float)
    direction = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    processus = db.relationship('Processus', back_populates='liens')
    etape_source = db.relationship('EtapeProcessus', foreign_keys=[etape_source_id], backref='liens_sortants')
    etape_cible = db.relationship('EtapeProcessus', foreign_keys=[etape_cible_id], backref='liens_entrants')

# -------------------- ZONE RISQUE PROCESSUS --------------------
class ZoneRisqueProcessus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    processus_id = db.Column(db.Integer, db.ForeignKey('processus.id'))
    etape_source_id = db.Column(db.Integer, db.ForeignKey('etape_processus.id'))
    etape_cible_id = db.Column(db.Integer, db.ForeignKey('etape_processus.id'))
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    type_risque = db.Column(db.String(100))
    niveau_risque = db.Column(db.String(20))
    impact = db.Column(db.Text)
    mesures_controle = db.Column(db.Text)
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    processus = db.relationship('Processus', back_populates='zones_risque')
    etape_source = db.relationship('EtapeProcessus', foreign_keys=[etape_source_id], backref='zones_risque_source')
    etape_cible = db.relationship('EtapeProcessus', foreign_keys=[etape_cible_id], backref='zones_risque_cible')
    responsable = db.relationship('User', backref='zones_risque_geres')

# -------------------- CONTROLE PROCESSUS --------------------
class ControleProcessus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    processus_id = db.Column(db.Integer, db.ForeignKey('processus.id'))
    etape_id = db.Column(db.Integer, db.ForeignKey('etape_processus.id'))
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    type_controle = db.Column(db.String(100))
    frequence = db.Column(db.String(50))
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    statut = db.Column(db.String(20), default='actif')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    processus = db.relationship('Processus', back_populates='controles')
    etape = db.relationship('EtapeProcessus', back_populates='controles')
    responsable = db.relationship('User', backref='controles_geres')

# -------------------- ETAPE PROCESSUS --------------------
class EtapeProcessus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    processus_id = db.Column(db.Integer, db.ForeignKey('processus.id'))
    ordre = db.Column(db.Integer, nullable=False)
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    duree_estimee = db.Column(db.String(50))
    inputs = db.Column(db.Text)
    outputs = db.Column(db.Text)
    
    # CHAMPS POUR L'ORGANIGRAMME FLUIDE
    type_etape = db.Column(db.String(20), default='action')
    position_x = db.Column(db.Integer, default=0)
    position_y = db.Column(db.Integer, default=0)
    couleur = db.Column(db.String(20), default='#007bff')
    largeur = db.Column(db.Integer, default=120)
    hauteur = db.Column(db.Integer, default=60)
    
    # TIMESTAMPS POUR SYNCHRO
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    processus = db.relationship('Processus', back_populates='etapes')
    responsable = db.relationship('User', backref='etapes_gerees')
    sous_etapes = db.relationship('SousEtapeProcessus', back_populates='etape', lazy=True)
    controles = db.relationship('ControleProcessus', back_populates='etape', lazy=True)

# -------------------- PROCESSUS --------------------
class Processus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    direction_id = db.Column(db.Integer, db.ForeignKey('direction.id'))
    service_id = db.Column(db.Integer, db.ForeignKey('service.id'))
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    version = db.Column(db.String(20))
    statut = db.Column(db.String(20), default='actif')
    
    # NOUVEAUX CHAMPS POUR SYNCHRONISATION
    a_besoin_sync = db.Column(db.Boolean, default=True)
    derniere_sync_organigramme = db.Column(db.DateTime)
    nb_etapes = db.Column(db.Integer, default=0)
    nb_liens = db.Column(db.Integer, default=0)

    # CHAMPS POUR ORGANIGRAMME FLUIDE
    largeur_canvas = db.Column(db.Integer, default=2000)
    hauteur_canvas = db.Column(db.Integer, default=1500)
    zoom_par_defaut = db.Column(db.Float, default=1.0)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    direction = db.relationship('Direction', back_populates='processus')
    service = db.relationship('Service', back_populates='processus')
    responsable = db.relationship('User', back_populates='processus_geres')
    etapes = db.relationship('EtapeProcessus', back_populates='processus', lazy=True, cascade='all, delete-orphan')
    zones_risque = db.relationship('ZoneRisqueProcessus', back_populates='processus', lazy=True)
    controles = db.relationship('ControleProcessus', back_populates='processus', lazy=True)
    liens = db.relationship('LienProcessus', back_populates='processus', lazy=True, cascade='all, delete-orphan')

# -------------------- VEILLE REGLEMENTAIRE --------------------
class VeilleReglementaire(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    titre = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text)
    reference = db.Column(db.String(100))
    type_reglementation = db.Column(db.String(100))
    organisme_emetteur = db.Column(db.String(200))
    date_publication = db.Column(db.Date)
    date_application = db.Column(db.Date)
    statut = db.Column(db.String(20), default='en_vigueur')
    impact_estime = db.Column(db.String(20))
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    createur = db.relationship('User', back_populates='veilles_crees', foreign_keys=[created_by])
    actions = db.relationship('ActionConformite', back_populates='veille', lazy=True)

# -------------------- ACTION CONFORMITE --------------------
class ActionConformite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    veille_id = db.Column(db.Integer, db.ForeignKey('veille_reglementaire.id'))
    description = db.Column(db.Text, nullable=False)
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    date_echeance = db.Column(db.Date)
    statut = db.Column(db.String(20), default='a_faire')
    date_accomplissement = db.Column(db.Date)
    commentaire = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    veille = db.relationship('VeilleReglementaire', back_populates='actions')
    responsable = db.relationship('User', back_populates='actions_conformite', foreign_keys=[responsable_id])

# -------------------- AUDIT --------------------
class Audit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(50), unique=True, nullable=False)
    titre = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    type_audit = db.Column(db.String(50), nullable=False)
    statut = db.Column(db.String(50), default='planifie')
    date_debut_prevue = db.Column(db.Date)
    date_fin_prevue = db.Column(db.Date)
    date_debut_reelle = db.Column(db.Date)
    date_fin_reelle = db.Column(db.Date)
    portee = db.Column(db.Text)
    objectifs = db.Column(db.Text)
    criteres = db.Column(db.Text)
    processus_id = db.Column(db.Integer, db.ForeignKey('processus.id'))
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    equipe_audit_ids = db.Column(db.String(500))
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relations
    processus = db.relationship('Processus', backref='audits')
    responsable = db.relationship('User', foreign_keys=[responsable_id], backref='audits_responsable')
    createur = db.relationship('User', foreign_keys=[created_by])

    constatations = db.relationship('Constatation', back_populates='audit', lazy=True, cascade='all, delete-orphan')
    recommandations = db.relationship('Recommandation', back_populates='audit', lazy=True, cascade='all, delete-orphan')
    plans_action = db.relationship('PlanAction', back_populates='audit', lazy=True, cascade='all, delete-orphan')

    def get_equipe_audit(self):
        if self.equipe_audit_ids:
            return User.query.filter(User.id.in_([int(id) for id in self.equipe_audit_ids.split(',')])).all()
        return []

# -------------------- CONSTATATION --------------------
class Constatation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text, nullable=False)
    type_constatation = db.Column(db.String(50), nullable=False)
    gravite = db.Column(db.String(50))
    processus_concerne = db.Column(db.String(200))
    cause_racine = db.Column(db.Text)
    preuves = db.Column(db.Text)
    audit_id = db.Column(db.Integer, db.ForeignKey('audit.id'), nullable=False)
    risque_id = db.Column(db.Integer, db.ForeignKey('risques.id'))
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relations
    audit = db.relationship('Audit', back_populates='constatations')
    risque = db.relationship('Risque', backref='constatations')
    createur = db.relationship('User', foreign_keys=[created_by])
    recommandations = db.relationship('Recommandation', back_populates='constatation', lazy=True)

# -------------------- RECOMMANDATION --------------------
class Recommandation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    description = db.Column(db.Text, nullable=False)
    type_recommandation = db.Column(db.String(50), nullable=False)
    delai_mise_en_oeuvre = db.Column(db.String(50))
    date_echeance = db.Column(db.Date)
    statut = db.Column(db.String(50), default='a_traiter')
    audit_id = db.Column(db.Integer, db.ForeignKey('audit.id'), nullable=False)
    constatation_id = db.Column(db.Integer, db.ForeignKey('constatation.id'))
    risque_id = db.Column(db.Integer, db.ForeignKey('risques.id'), nullable=True)
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    taux_avancement = db.Column(db.Integer, default=0)

    # Relations
    audit = db.relationship('Audit', back_populates='recommandations')
    constatation = db.relationship('Constatation', back_populates='recommandations')
    risque = db.relationship('Risque', backref='recommandations')
    responsable = db.relationship('User', foreign_keys=[responsable_id])
    createur = db.relationship('User', foreign_keys=[created_by])
    plan_action = db.relationship('PlanAction', back_populates='recommandation', uselist=False, lazy=True)

# -------------------- PLAN ACTION --------------------
class PlanAction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    date_debut = db.Column(db.Date)
    date_fin_prevue = db.Column(db.Date)
    date_fin_reelle = db.Column(db.Date)
    statut = db.Column(db.String(50), default='en_attente')
    pourcentage_realisation = db.Column(db.Integer, default=0)
    audit_id = db.Column(db.Integer, db.ForeignKey('audit.id'), nullable=False)
    recommandation_id = db.Column(db.Integer, db.ForeignKey('recommandation.id'))
    risque_id = db.Column(db.Integer, db.ForeignKey('risques.id'))
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relations
    audit = db.relationship('Audit', back_populates='plans_action')
    recommandation = db.relationship('Recommandation', back_populates='plan_action')
    risque = db.relationship('Risque', backref='plans_action')
    responsable = db.relationship('User', foreign_keys=[responsable_id])
    createur = db.relationship('User', foreign_keys=[created_by])
    etapes = db.relationship('EtapePlanAction', backref='plan_action', lazy=True, cascade='all, delete-orphan')

# -------------------- ETAPE PLAN ACTION --------------------
class EtapePlanAction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    plan_action_id = db.Column(db.Integer, db.ForeignKey('plan_action.id'), nullable=False)
    ordre = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text, nullable=False)
    date_echeance = db.Column(db.Date)
    statut = db.Column(db.String(50), default='a_faire')
    responsable_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    responsable = db.relationship('User', foreign_keys=[responsable_id])

# -------------------- HISTORIQUE MODIFICATION --------------------
class HistoriqueModification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    entite_type = db.Column(db.String(50))
    entite_id = db.Column(db.Integer)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    modifications = db.Column(db.JSON)
    date_modification = db.Column(db.DateTime, default=datetime.utcnow)
    
    utilisateur = db.relationship('User')

# -------------------- ALERTE --------------------
class Alerte(db.Model):
    __tablename__ = 'alertes'
    
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(50))
    gravite = db.Column(db.String(20))
    titre = db.Column(db.String(200))
    description = db.Column(db.Text)
    entite_type = db.Column(db.String(50))
    entite_id = db.Column(db.Integer)
    est_lue = db.Column(db.Boolean, default=False)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    createur = db.relationship('User', backref='alertes_crees')

# ==================== MODÈLES POUR ORGANIGRAMME FLUIDE ====================

class ZoneRisqueOrganigramme(db.Model):
    """Zones de risque positionnées sur l'organigramme"""
    id = db.Column(db.Integer, primary_key=True)
    processus_id = db.Column(db.Integer, db.ForeignKey('processus.id'))
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    type_risque = db.Column(db.String(100))
    niveau_risque = db.Column(db.String(20), default='moyen')
    couleur = db.Column(db.String(20), default='#ffeb3b')
    etapes_associees = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    processus = db.relationship('Processus', backref='zones_risque_organigramme')

class PointDecision(db.Model):
    """Points de décision (losanges) pour les embranchements"""
    id = db.Column(db.Integer, primary_key=True)
    processus_id = db.Column(db.Integer, db.ForeignKey('processus.id'))
    etape_id = db.Column(db.Integer, db.ForeignKey('etape_processus.id'))
    question = db.Column(db.String(300), nullable=False)
    position_x = db.Column(db.Integer, default=0)
    position_y = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    processus = db.relationship('Processus', backref='points_decision')
    etape = db.relationship('EtapeProcessus', backref='points_decision')

# -------------------- MODÈLES AUDIT COMPLÉMENTAIRES --------------------

class LigneOrganisation(db.Model):
    __tablename__ = 'lignes_organisation'
    
    id = db.Column(db.Integer, primary_key=True)
    processus_id = db.Column(db.Integer, db.ForeignKey('processus.id'), nullable=False)
    type_ligne = db.Column(db.String(20), nullable=False)
    position_x = db.Column(db.Integer, default=0)
    position_y = db.Column(db.Integer, default=0)
    couleur = db.Column(db.String(7), default='#6c757d')
    epaisseur = db.Column(db.Integer, default=2)
    style = db.Column(db.String(20), default='solid')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    processus = db.relationship('Processus', backref=db.backref('lignes_organisation', lazy=True, cascade='all, delete-orphan'))

class TitreOrganisation(db.Model):
    __tablename__ = 'titres_organisation'
    
    id = db.Column(db.Integer, primary_key=True)
    processus_id = db.Column(db.Integer, db.ForeignKey('processus.id'), nullable=False)
    texte = db.Column(db.String(200), nullable=False)
    position_x = db.Column(db.Integer, default=0)
    position_y = db.Column(db.Integer, default=0)
    taille_police = db.Column(db.Integer, default=20)
    couleur = db.Column(db.String(7), default='#000000')
    gras = db.Column(db.Boolean, default=False)
    italique = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    processus = db.relationship('Processus', backref=db.backref('titres_organisation', lazy=True, cascade='all, delete-orphan'))

# -------------------- CONFIGURATIONS AUDIT --------------------

class ConfigurationAudit(db.Model):
    """Configuration des paramètres d'audit"""
    __tablename__ = 'configurations_audit'
    
    id = db.Column(db.Integer, primary_key=True)
    nom_config = db.Column(db.String(100), nullable=False, unique=True)
    type_audit = db.Column(db.String(50), nullable=False)
    duree_standard = db.Column(db.Integer, default=30)
    seuil_gravite_min = db.Column(db.Integer, default=3)
    seuil_gravite_max = db.Column(db.Integer, default=5)
    categories_audit = db.Column(db.JSON)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class TemplateConstatation(db.Model):
    """Templates de constatations prédéfinies"""
    __tablename__ = 'templates_constatations'
    
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(50), nullable=False)
    titre = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    type_constatation = db.Column(db.String(50), nullable=False)
    gravite_defaut = db.Column(db.String(20), default='moyenne')
    processus_concerne = db.Column(db.String(200))
    cause_racine_typique = db.Column(db.Text)
    recommandation_standard = db.Column(db.Text)
    est_actif = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class TemplateRecommandation(db.Model):
    """Templates de recommandations prédéfinies"""
    __tablename__ = 'templates_recommandations'
    
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text, nullable=False)
    type_recommandation = db.Column(db.String(50), nullable=False)
    delai_mise_en_oeuvre_standard = db.Column(db.String(50))
    responsable_type = db.Column(db.String(50))
    est_actif = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
class ProcessusActivite(db.Model):
    __tablename__ = 'processus_activite'
    
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    direction_id = db.Column(db.Integer, db.ForeignKey('direction.id'))
    service_id = db.Column(db.Integer, db.ForeignKey('service.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    is_archived = db.Column(db.Boolean, default=False)
    archived_at = db.Column(db.DateTime)
    
    # Relations
    direction = db.relationship('Direction', backref='processus_activites')
    service = db.relationship('Service', backref='processus_activites')
    createur = db.relationship('User', backref='processus_activites_crees')
    elements = db.relationship('ElementLogigramme', backref='activite', cascade='all, delete-orphan', lazy=True)
    liens = db.relationship('LienLogigramme', backref='activite', cascade='all, delete-orphan', lazy=True)

    def archiver(self):
        self.is_archived = True
        self.archived_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def restaurer(self):
        self.is_archived = False
        self.archived_at = None
        self.updated_at = datetime.utcnow()

    def to_dict(self):
        return {
            'id': self.id,
            'nom': self.nom,
            'description': self.description,
            'direction_id': self.direction_id,
            'service_id': self.service_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'created_by': self.created_by,
            'is_archived': self.is_archived,
            'archived_at': self.archived_at.isoformat() if self.archived_at else None,
            'direction': self.direction.nom if self.direction else None,
            'service': self.service.nom if self.service else None
        }

class ElementLogigramme(db.Model):
    __tablename__ = 'element_logigramme'
    id = db.Column(db.Integer, primary_key=True)
    activite_id = db.Column(db.Integer, db.ForeignKey('processus_activite.id'))
    type_element = db.Column(db.String(50), nullable=False)  # 'debut', 'action', 'controle', 'risque', 'fin'
    libelle = db.Column(db.String(500), nullable=False)
    description = db.Column(db.Text)
    position_x = db.Column(db.Integer, default=0)
    position_y = db.Column(db.Integer, default=0)
    style = db.Column(db.JSON)  # Pour stocker le style personnalisé
    
    # Relations
    liens_sortants = db.relationship('LienLogigramme', foreign_keys='LienLogigramme.element_source_id', backref='source')
    liens_entrants = db.relationship('LienLogigramme', foreign_keys='LienLogigramme.element_cible_id', backref='cible')

class LienLogigramme(db.Model):
    __tablename__ = 'lien_logigramme'
    id = db.Column(db.Integer, primary_key=True)
    activite_id = db.Column(db.Integer, db.ForeignKey('processus_activite.id'))
    element_source_id = db.Column(db.Integer, db.ForeignKey('element_logigramme.id'))
    element_cible_id = db.Column(db.Integer, db.ForeignKey('element_logigramme.id'))
    libelle = db.Column(db.String(200))
    style = db.Column(db.JSON)  # Pour le style de la ligne

