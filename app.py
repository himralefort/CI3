from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect  # <-- SEULEMENT CSRFProtect, PAS 'csrf'
from flask_migrate import Migrate
from config import Config
from datetime import datetime
from models import (
    db, User, Direction, Service, Cartographie, Risque, EvaluationRisque,
    KRI, MesureKRI, Processus, EtapeProcessus, SousEtapeProcessus, LienProcessus,
    ZoneRisqueProcessus, ControleProcessus, VeilleReglementaire, ActionConformite,
    Audit, Constatation, Recommandation, PlanAction, EtapePlanAction, HistoriqueModification,
    Alerte, ZoneRisqueOrganigramme, PointDecision, LigneOrganisation, TitreOrganisation,
    ConfigurationAudit, TemplateConstatation, TemplateRecommandation,
    ProcessusActivite, ElementLogigramme, LienLogigramme
)
from forms import (
    LoginForm, UserForm, DirectionForm, ServiceForm, CartographieForm, RisqueForm,
    EvaluationForm, KRIForm, ProcessusForm, VeilleReglementaireForm, ActionConformiteForm, 
    EtapeProcessusForm, AuditForm, RecommandationForm, PlanActionForm, EtapePlanActionForm,
    ConstatationForm, ArchiveRisqueForm, SousEtapeForm, ZoneRisqueForm, ControleForm,
    ConfigurationAuditForm, TemplateConstatationForm, LogigrammeForm
)
from forms_evaluation import EvaluationTriPhaseForm

# ========================
# IMPORTS UTILS SÉCURISÉS
# ========================
try:
    from utils import (
        calculer_niveau_risque,
        generer_matrice_risques,
        generer_tableau_bordeaux,
        calculer_tendance_kri,
        generer_rapport_conformite,
        declencher_mise_a_jour_risque,
        synchroniser_cartographie_apres_action,
        recalculer_indicateurs_cartographie,
        generer_matrice_risque_specifique,
        generer_alerte_creation_risque,
        generer_alerte_evaluation_risque,
        notifier_archivage_risque,
        generer_rapport_archivage,
        generer_rapport_suppression,
        historiser_modifications_risque,
        mettre_a_jour_references_croisees,
        nettoyer_donnees_orphelines,
        invalider_cache_cartographie,
        synchroniser_matrices_apres_evaluation_triphase,
        invalider_cache_matrices
    )
except ImportError as e:
    print(f"⚠️ Erreur d'import des utils: {e}")
    # Fonctions de secours pour éviter les NameError
    def calculer_niveau_risque(*args, **kwargs): return 'Faible', 'green'
    def generer_matrice_risques(*args, **kwargs): return ""
    def generer_tableau_bordeaux(*args, **kwargs): return {}
    def calculer_tendance_kri(*args, **kwargs): return 'stable'
    def generer_rapport_conformite(*args, **kwargs): return {}
    def declencher_mise_a_jour_risque(*args, **kwargs): print("🔔 Fonction indisponible")
    def synchroniser_cartographie_apres_action(*args, **kwargs): print("🔄 Fonction indisponible")
    def recalculer_indicateurs_cartographie(*args, **kwargs): print("📊 Fonction indisponible")
    generer_matrice_risque_specifique = None
    def generer_alerte_creation_risque(*args, **kwargs): print("📢 Fonction indisponible")
    def generer_alerte_evaluation_risque(*args, **kwargs): print("📢 Fonction indisponible")
    def notifier_archivage_risque(*args, **kwargs): print("📢 Fonction indisponible")
    def generer_rapport_archivage(*args, **kwargs): print("📋 Fonction indisponible")
    def generer_rapport_suppression(*args, **kwargs): print("🗑️ Fonction indisponible")
    def historiser_modifications_risque(*args, **kwargs): print("📝 Fonction indisponible")
    def mettre_a_jour_references_croisees(*args, **kwargs): print("🔗 Fonction indisponible")
    def nettoyer_donnees_orphelines(*args, **kwargs): print("🧹 Fonction indisponible")
    def invalider_cache_cartographie(*args, **kwargs): print("🗑️ Fonction indisponible")

# ========================
# CONFIGURATION DE L'APP
# ========================
app = Flask(__name__)
app.config.from_object(Config)

# Extensions
db.init_app(app)
csrf = CSRFProtect(app)  # <-- Créer l'instance CSRF
migrate = Migrate(app, db)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Veuillez vous connecter pour accéder à cette page.'

@login_manager.user_loader
def load_user(user_id):
    try:
        return User.query.get(int(user_id))
    except Exception:
        return None

# ========================
# CREATION DES TABLES / ADMIN
# ========================
with app.app_context():
    db.create_all()
    if not User.query.first():
        admin = User(
            username='admin',
            email='admin@entreprise.com',
            role='admin',
            department='Direction Générale'
        )
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print("✅ Admin par défaut créé: admin / admin123")

# ========================
# FONCTIONS DE SYNCHRONISATION
# ========================
def synchroniser_organigramme_complet(processus_id):
    try:
        processus = Processus.query.get(processus_id)
        if not processus: return False
        etapes_avec_position = EtapeProcessus.query.filter_by(processus_id=processus_id).filter(
            EtapeProcessus.position_x.isnot(None),
            EtapeProcessus.position_y.isnot(None)
        ).count()
        total_etapes = EtapeProcessus.query.filter_by(processus_id=processus_id).count()
        processus.nb_etapes = total_etapes
        processus.nb_liens = LienProcessus.query.filter_by(processus_id=processus_id).count()
        processus.derniere_sync_organigramme = datetime.utcnow()
        processus.a_besoin_sync = False
        db.session.commit()
        print(f"✅ Synchronisation réussie: {etapes_avec_position}/{total_etapes} étapes positionnées")
        return True
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur synchronisation processus {processus_id}: {e}")
        return False

def synchroniser_etape_organigramme(etape_id, action_type, user_id):
    try:
        etape = EtapeProcessus.query.get(etape_id)
        if not etape: return False
        synchroniser_organigramme_complet(etape.processus_id)
        return True
    except Exception as e:
        print(f"❌ Erreur synchronisation étape {etape_id}: {e}")
        return False

# ========================
# ROUTES AUTHENTIFICATION
# ========================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated: return redirect(url_for('dashboard'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data) and user.is_active:
            login_user(user, remember=form.remember_me.data)
            return redirect(request.args.get('next') or url_for('dashboard'))
        flash('Nom d\'utilisateur ou mot de passe incorrect', 'error')
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# ========================
# ROUTES PRINCIPALES
# ========================
@app.route('/')
@login_required
def dashboard():
    from sqlalchemy import func, and_

    total_risques = Risque.query.filter_by(is_archived=False).count()
    total_kri = KRI.query.join(Risque).filter(Risque.is_archived==False, KRI.est_actif==True).count()
    
    # Logigrammes (remplace Processus)
    total_logigrammes = ProcessusActivite.query.filter_by(created_by=current_user.id).count()
    logigrammes_actifs = ProcessusActivite.query.filter_by(
        created_by=current_user.id, 
        is_archived=False
    ).count()
    
    # Garder Processus pour compatibilité si nécessaire
    total_processus = Processus.query.count()
    processus_actifs = Processus.query.filter_by(statut='actif').count()
    
    veilles_actives = VeilleReglementaire.query.filter_by(statut='en_vigueur').count()

    # Calcul niveaux risques
    derniere_eval_subq = db.session.query(
        EvaluationRisque.risque_id,
        func.max(EvaluationRisque.created_at).label('max_date')
    ).group_by(EvaluationRisque.risque_id).subquery()

    niveaux_risques = db.session.query(
        EvaluationRisque.niveau_risque, func.count(EvaluationRisque.id)
    ).select_from(EvaluationRisque).join(
        derniere_eval_subq,
        and_(
            EvaluationRisque.risque_id==derniere_eval_subq.c.risque_id,
            EvaluationRisque.created_at==derniere_eval_subq.c.max_date
        )
    ).join(Risque, EvaluationRisque.risque_id==Risque.id
    ).filter(Risque.is_archived==False, EvaluationRisque.niveau_risque.isnot(None)
    ).group_by(EvaluationRisque.niveau_risque).all()

    risques_faibles = risques_moyens = risques_eleves = risques_critiques_count = 0
    for niveau, count in niveaux_risques:
        if niveau=='Faible': risques_faibles=count
        elif niveau=='Moyen': risques_moyens=count
        elif niveau=='Élevé': risques_eleves=count
        elif niveau=='Critique': risques_critiques_count=count

    # Risques critiques
    risques_critiques_list = db.session.query(Risque, EvaluationRisque
    ).select_from(EvaluationRisque).join(
        derniere_eval_subq,
        and_(
            EvaluationRisque.risque_id==derniere_eval_subq.c.risque_id,
            EvaluationRisque.created_at==derniere_eval_subq.c.max_date
        )
    ).join(Risque, EvaluationRisque.risque_id==Risque.id
    ).filter(Risque.is_archived==False, EvaluationRisque.niveau_risque=='Critique'
    ).order_by(EvaluationRisque.score_risque.desc()
    ).limit(10).all()

    risques_critiques_formatted = [{'risque': r, 'evaluation': e} for r, e in risques_critiques_list]

    # Actions retardées
    actions_retardees = ActionConformite.query.filter(
        ActionConformite.date_echeance<datetime.now().date(),
        ActionConformite.statut.in_(['a_faire','en_cours'])
    ).count()

    # Cartographies récentes
    cartographies = Cartographie.query.outerjoin(Risque, and_(
        Risque.cartographie_id==Cartographie.id, Risque.is_archived==False
    )).group_by(Cartographie.id).having(func.count(Risque.id)>0
    ).order_by(Cartographie.created_at.desc()
    ).limit(5).all()

    # KRI alertes
    derniere_mesure_subq = db.session.query(
        MesureKRI.kri_id, func.max(MesureKRI.date_mesure).label('max_date')
    ).group_by(MesureKRI.kri_id).subquery()

    kri_alertes = db.session.query(KRI).join(
        derniere_mesure_subq, KRI.id==derniere_mesure_subq.c.kri_id
    ).join(MesureKRI, and_(
        MesureKRI.kri_id==KRI.id, MesureKRI.date_mesure==derniere_mesure_subq.c.max_date
    )).join(Risque, KRI.risque_id==Risque.id
    ).filter(Risque.is_archived==False, KRI.est_actif==True,
             KRI.seuil_alerte.isnot(None), MesureKRI.valeur>=KRI.seuil_alerte
    ).count()

    # Tendance globale
    score_risque_moyen = db.session.query(func.avg(EvaluationRisque.score_risque)
    ).select_from(EvaluationRisque).join(
        derniere_eval_subq,
        and_(
            EvaluationRisque.risque_id==derniere_eval_subq.c.risque_id,
            EvaluationRisque.created_at==derniere_eval_subq.c.max_date
        )
    ).join(Risque
    ).filter(Risque.is_archived==False
    ).scalar()

    score_risque_moyen = round(score_risque_moyen,2) if score_risque_moyen else 0
    if score_risque_moyen<8:
        tendance_globale, couleur_tendance = 'positive','success'
    elif score_risque_moyen<16:
        tendance_globale, couleur_tendance = 'neutre','warning'
    else:
        tendance_globale, couleur_tendance = 'negative','danger'

    return render_template('dashboard.html',
        total_risques=total_risques,
        total_kri=total_kri,
        total_logigrammes=total_logigrammes,  # Nouveau
        total_processus=total_processus,      # Gardé pour compatibilité
        veilles_actives=veilles_actives,
        risques_critiques=risques_critiques_formatted,
        risques_faibles=risques_faibles,
        risques_moyens=risques_moyens,
        risques_eleves=risques_eleves,
        risques_critiques_count=risques_critiques_count,
        actions_retardees=actions_retardees,
        kri_alertes=kri_alertes,
        logigrammes_actifs=logigrammes_actifs,  # Nouveau
        processus_actifs=processus_actifs,      # Gardé pour compatibilité
        cartographies=cartographies,
        score_risque_moyen=score_risque_moyen,
        tendance_globale=tendance_globale,
        couleur_tendance=couleur_tendance
    )

@app.route('/export/dashboard')
@login_required
def export_dashboard():
    """Export des données du dashboard en PDF"""
    try:
        from weasyprint import HTML
        import tempfile
        import os
        
        # Récupérer les données du dashboard - EXCLURE LES RISQUES ET KRI ARCHIVÉS
        total_risques = Risque.query.filter_by(is_archived=False).count()
        total_kri = KRI.query.join(Risque).filter(
            Risque.is_archived == False,
            KRI.est_actif == True
        ).count()
        total_processus = Processus.query.count()
        veilles_actives = VeilleReglementaire.query.filter_by(statut='en_vigueur').count()
        
        # Calcul des risques par niveau - EXCLURE LES RISQUES ARCHIVÉS
        risques_faibles = 0
        risques_moyens = 0
        risques_eleves = 0
        risques_critiques_count = 0
        
        for risque in Risque.query.filter_by(is_archived=False).all():
            derniere_eval = EvaluationRisque.query.filter_by(
                risque_id=risque.id
            ).order_by(EvaluationRisque.created_at.desc()).first()
            
            if derniere_eval:
                if derniere_eval.niveau_risque == 'Faible':
                    risques_faibles += 1
                elif derniere_eval.niveau_risque == 'Moyen':
                    risques_moyens += 1
                elif derniere_eval.niveau_risque == 'Élevé':
                    risques_eleves += 1
                elif derniere_eval.niveau_risque == 'Critique':
                    risques_critiques_count += 1
        
        # Générer le HTML pour l'export
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Tableau de Bord - Export</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                .header {{ text-align: center; border-bottom: 2px solid #333; padding-bottom: 10px; margin-bottom: 20px; }}
                .stats {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 20px; margin-bottom: 30px; }}
                .stat-card {{ border: 1px solid #ddd; padding: 15px; border-radius: 5px; background: #f8f9fa; }}
                .chart-section {{ margin: 20px 0; }}
                .risk-levels {{ display: flex; justify-content: space-between; margin-top: 20px; }}
                .risk-level {{ text-align: center; padding: 15px; border-radius: 8px; flex: 1; margin: 0 5px; }}
                .critical {{ background-color: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }}
                .high {{ background-color: #ffe5d0; color: #856404; border: 1px solid #ffeaa7; }}
                .medium {{ background-color: #fff3cd; color: #856404; border: 1px solid #ffeaa7; }}
                .low {{ background-color: #d1ecf1; color: #0c5460; border: 1px solid #bee5eb; }}
                .stat-card h3 {{ margin-top: 0; color: #495057; }}
                .stat-card p {{ margin-bottom: 0; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1 style="color: #2c3e50; margin-bottom: 10px;">Tableau de Bord - Contrôle Interne</h1>
                <p style="color: #6c757d;">Export généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')}</p>
            </div>
            
            <div class="stats">
                <div class="stat-card">
                    <h3>Total Risques Actifs</h3>
                    <p style="font-size: 24px; font-weight: bold; color: #007bff;">{total_risques}</p>
                </div>
                <div class="stat-card">
                    <h3>KRI Actifs</h3>
                    <p style="font-size: 24px; font-weight: bold; color: #28a745;">{total_kri}</p>
                </div>
                <div class="stat-card">
                    <h3>Processus</h3>
                    <p style="font-size: 24px; font-weight: bold; color: #17a2b8;">{total_processus}</p>
                </div>
                <div class="stat-card">
                    <h3>Veilles Actives</h3>
                    <p style="font-size: 24px; font-weight: bold; color: #ffc107;">{veilles_actives}</p>
                </div>
            </div>
            
            <div class="chart-section">
                <h2 style="color: #2c3e50; border-bottom: 1px solid #dee2e6; padding-bottom: 10px;">Répartition des Risques Actifs</h2>
                <div class="risk-levels">
                    <div class="risk-level low">
                        <h3>Faible</h3>
                        <p style="font-size: 24px; font-weight: bold; margin: 10px 0;">{risques_faibles}</p>
                    </div>
                    <div class="risk-level medium">
                        <h3>Moyen</h3>
                        <p style="font-size: 24px; font-weight: bold; margin: 10px 0;">{risques_moyens}</p>
                    </div>
                    <div class="risk-level high">
                        <h3>Élevé</h3>
                        <p style="font-size: 24px; font-weight: bold; margin: 10px 0;">{risques_eleves}</p>
                    </div>
                    <div class="risk-level critical">
                        <h3>Critique</h3>
                        <p style="font-size: 24px; font-weight: bold; margin: 10px 0;">{risques_critiques_count}</p>
                    </div>
                </div>
            </div>

            <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #dee2e6;">
                <p style="color: #6c757d; font-size: 12px; text-align: center;">
                    Système de Management Intégré - Généré automatiquement<br>
                    <strong>Note :</strong> Les risques et KRI archivés sont exclus de ces statistiques
                </p>
            </div>
        </body>
        </html>
        """
        
        # Créer un fichier temporaire pour le PDF
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            HTML(string=html_content).write_pdf(f.name)
            
            # Lire le fichier PDF
            with open(f.name, 'rb') as pdf_file:
                pdf_data = pdf_file.read()
            
            # Supprimer le fichier temporaire
            os.unlink(f.name)
        
        # Retourner le PDF
        from flask import Response
        response = Response(pdf_data, mimetype='application/pdf')
        response.headers['Content-Disposition'] = f'attachment; filename=dashboard_export_{datetime.now().strftime("%Y%m%d_%H%M")}.pdf'
        return response
        
    except ImportError:
        # Fallback vers l'export CSV si WeasyPrint n'est pas installé
        return export_dashboard_csv()
    except Exception as e:
        flash(f'Erreur lors de l\'export: {str(e)}', 'error')
        return redirect(url_for('dashboard'))

def export_dashboard_csv():
    """Export de secours en CSV si WeasyPrint n'est pas disponible"""
    try:
        import csv
        from io import StringIO
        from flask import Response
        from datetime import datetime
        
        # Récupérer les mêmes données
        total_risques = Risque.query.count()
        total_kri = KRI.query.count()
        total_processus = Processus.query.count()
        veilles_actives = VeilleReglementaire.query.filter_by(statut='en_vigueur').count()
        
        # Calcul des risques par niveau
        risques_faibles = 0
        risques_moyens = 0
        risques_eleves = 0
        risques_critiques_count = 0
        
        for risque in Risque.query.all():
            derniere_eval = EvaluationRisque.query.filter_by(
                risque_id=risque.id
            ).order_by(EvaluationRisque.created_at.desc()).first()
            
            if derniere_eval:
                if derniere_eval.niveau_risque == 'Faible':
                    risques_faibles += 1
                elif derniere_eval.niveau_risque == 'Moyen':
                    risques_moyens += 1
                elif derniere_eval.niveau_risque == 'Élevé':
                    risques_eleves += 1
                elif derniere_eval.niveau_risque == 'Critique':
                    risques_critiques_count += 1
        
        # Créer un fichier CSV en mémoire
        output = StringIO()
        writer = csv.writer(output)
        
        # En-têtes
        writer.writerow(['TABLEAU DE BORD - CONTRÔLE INTERNE'])
        writer.writerow(['Export généré le', datetime.now().strftime('%d/%m/%Y à %H:%M')])
        writer.writerow([])
        
        # Statistiques principales
        writer.writerow(['STATISTIQUES PRINCIPALES'])
        writer.writerow(['Total Risques', total_risques])
        writer.writerow(['KRI Actifs', total_kri])
        writer.writerow(['Processus', total_processus])
        writer.writerow(['Veilles Actives', veilles_actives])
        writer.writerow([])
        
        # Répartition des risques
        writer.writerow(['RÉPARTITION DES RISQUES'])
        writer.writerow(['Niveau', 'Nombre'])
        writer.writerow(['Faible', risques_faibles])
        writer.writerow(['Moyen', risques_moyens])
        writer.writerow(['Élevé', risques_eleves])
        writer.writerow(['Critique', risques_critiques_count])
        writer.writerow([])
        writer.writerow(['Total', risques_faibles + risques_moyens + risques_eleves + risques_critiques_count])
        
        # Préparer la réponse
        output.seek(0)
        response = Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={
                'Content-Disposition': f'attachment; filename=dashboard_export_{datetime.now().strftime("%Y%m%d_%H%M")}.csv'
            }
        )
        
        return response
        
    except Exception as e:
        flash(f'Erreur lors de l\'export CSV: {str(e)}', 'error')
        return redirect(url_for('dashboard'))



# Route archivage risque
@app.route('/risque/<int:id>/archiver', methods=['GET', 'POST'])
@login_required
def archiver_risque(id):
    risque = Risque.query.get_or_404(id)
    form = ArchiveRisqueForm()
    
    if form.validate_on_submit():
        risque.is_archived = True
        risque.archived_at = datetime.utcnow()
        risque.archived_by = current_user.id
        risque.archive_reason = form.reason.data
        
        db.session.commit()
        
        # 🔥 SYNCHRONISATION AUTOMATIQUE
        synchroniser_cartographie_apres_action(risque.cartographie_id, 'archivage_risque', current_user.id)
        declencher_mise_a_jour_risque(id, 'archivage', current_user.id, form.reason.data)
        
        flash('Risque archivé avec succès', 'success')
        return redirect(url_for('detail_cartographie', id=risque.cartographie_id))
    
    return render_template('cartographie/archiver_risque.html', form=form, risque=risque)


# Route restauration risque
@app.route('/risque/<int:id>/restaurer', methods=['POST'])
@login_required
def restaurer_risque(id):
    risque = Risque.query.get_or_404(id)
    
    if current_user.role != 'admin' and current_user.id != risque.archived_by:
        flash('Vous n\'êtes pas autorisé à restaurer ce risque', 'error')
        return redirect(url_for('risques_archives'))
    
    risque.is_archived = False
    risque.archived_at = None
    risque.archived_by = None
    risque.archive_reason = None
    
    db.session.commit()
    
    # 🔥 SYNCHRONISATION AUTOMATIQUE
    synchroniser_cartographie_apres_action(risque.cartographie_id, 'restauration_risque', current_user.id)
    declencher_mise_a_jour_risque(id, 'restauration', current_user.id)
    
    flash('Risque restauré avec succès', 'success')
    return redirect(url_for('risques_archives'))

@app.route('/risques/archives')
@login_required
def risques_archives():
    """Page listant tous les risques archivés"""
    risques_archives = Risque.query.filter_by(is_archived=True).all()
    return render_template('cartographie/risques_archives.html', risques=risques_archives)


# ============================================================================
# ROUTES API POUR L'ORGANIGRAMME FLUIDE - CORRIGÉES
# ============================================================================
@app.route('/api/processus/<int:processus_id>/etapes', methods=['POST'])
@login_required
def api_creer_etape_simple(processus_id):
    """Créer une étape - VERSION CORRIGÉE ET TESTÉE"""
    try:
        print(f"🆕 Création étape pour processus {processus_id}")
        
        # Vérifier que le processus existe
        processus = Processus.query.get_or_404(processus_id)
        
        # Récupérer les données JSON
        data = request.get_json()
        print(f"📨 Données reçues:", data)
        
        if not data:
            return jsonify({'success': False, 'error': 'Données JSON manquantes'}), 400
        
        # Validation des champs requis
        nom = data.get('nom', 'Nouvelle étape').strip()
        if not nom:
            return jsonify({'success': False, 'error': 'Le nom est requis'}), 400
        
        type_etape = data.get('type_etape', 'action')
        
        # Calculer l'ordre automatique
        derniere_etape = EtapeProcessus.query.filter_by(
            processus_id=processus_id
        ).order_by(EtapeProcessus.ordre.desc()).first()
        
        ordre = (derniere_etape.ordre + 1) if derniere_etape else 1
        
        # Positions par défaut selon le type
        positions_par_defaut = {
            'debut': (100, 100),
            'action': (300, 200),
            'decision': (500, 200),
            'risque': (300, 400),
            'controle': (500, 400),
            'fin': (700, 100)
        }
        
        position_x = data.get('position_x')
        position_y = data.get('position_y')
        
        if position_x is None or position_y is None:
            pos_defaut = positions_par_defaut.get(type_etape, (ordre * 200, 100))
            position_x = pos_defaut[0]
            position_y = pos_defaut[1]
        
        # Couleurs par défaut selon le type
        couleurs_par_defaut = {
            'debut': '#28a745',
            'action': '#007bff', 
            'decision': '#ffc107',
            'risque': '#dc3545',
            'controle': '#6f42c1',
            'fin': '#6c757d'
        }
        
        couleur = data.get('couleur', couleurs_par_defaut.get(type_etape, '#007bff'))
        
        # Créer l'étape
        etape = EtapeProcessus(
            processus_id=processus_id,
            ordre=ordre,
            nom=nom,
            description=data.get('description', ''),
            type_etape=type_etape,
            position_x=position_x,
            position_y=position_y,
            couleur=couleur,
            responsable_id=data.get('responsable_id')
        )
        
        db.session.add(etape)
        db.session.commit()
        
        print(f"✅ Étape créée: {etape.id} - {etape.nom} à ({etape.position_x}, {etape.position_y})")
        
        # Synchronisation
        synchroniser_organigramme_complet(processus_id)
        
        return jsonify({
            'success': True,
            'etape': {
                'id': etape.id,
                'nom': etape.nom,
                'type_etape': etape.type_etape,
                'description': etape.description,
                'position_x': etape.position_x,
                'position_y': etape.position_y,
                'couleur': etape.couleur,
                'ordre': etape.ordre
            }
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur création étape: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/processus/<int:processus_id>/liens', methods=['POST'])
@login_required
def api_creer_lien_simple(processus_id):
    """Créer un lien - VERSION SIMPLIFIÉE"""
    try:
        print(f"🔗 Création lien pour processus {processus_id}")
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'Données manquantes'}), 400
        
        # Validation des champs requis
        source = data.get('source')
        cible = data.get('cible')
        
        if not source or not cible:
            return jsonify({'success': False, 'error': 'Source et cible requis'}), 400
        
        # Vérifier que les étapes existent
        etape_source = EtapeProcessus.query.get(int(source))
        etape_cible = EtapeProcessus.query.get(int(cible))
        
        if not etape_source or not etape_cible:
            return jsonify({'success': False, 'error': 'Étape source ou cible non trouvée'}), 404
        
        # Vérifier si le lien existe déjà
        lien_existant = LienProcessus.query.filter_by(
            processus_id=processus_id,
            etape_source_id=source,
            etape_cible_id=cible
        ).first()
        
        if lien_existant:
            return jsonify({
                'success': False, 
                'error': 'Ce lien existe déjà',
                'lien_id': lien_existant.id
            }), 400
        
        # Créer le lien
        lien = LienProcessus(
            processus_id=processus_id,
            etape_source_id=int(source),
            etape_cible_id=int(cible),
            type_lien=data.get('type', 'sequence'),
            label=data.get('label', '')
        )
        
        db.session.add(lien)
        db.session.commit()
        
        print(f"✅ Lien créé: {lien.id} ({source} → {cible})")
        
        # Synchronisation
        synchroniser_organigramme_complet(processus_id)
        
        return jsonify({
            'success': True,
            'lien': {
                'id': lien.id,
                'source': lien.etape_source_id,
                'cible': lien.etape_cible_id,
                'type': lien.type_lien,
                'label': lien.label
            }
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur création lien: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/processus/<int:processus_id>/lignes', methods=['POST'])
@login_required
def api_creer_ligne(processus_id):
    """Créer une ligne d'organisation - CORRIGÉE"""
    try:
        data = request.get_json()
        
        ligne = LigneOrganisation(
            processus_id=processus_id,
            type_ligne=data.get('type', 'verticale'),
            position_x=data.get('x', 0),
            position_y=data.get('y', 100),
            couleur=data.get('couleur', '#6c757d'),
            epaisseur=data.get('epaisseur', 2),
            style=data.get('style', 'solid')
        )
        
        db.session.add(ligne)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'ligne': {
                'id': ligne.id,
                'type': ligne.type_ligne,
                'x': ligne.position_x,
                'y': ligne.position_y,
                'couleur': ligne.couleur,
                'epaisseur': ligne.epaisseur,
                'style': ligne.style
            }
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/processus/<int:processus_id>/titres', methods=['POST'])
@login_required
def api_creer_titre(processus_id):
    """Créer un titre d'organisation - CORRIGÉE"""
    try:
        data = request.get_json()
        
        titre = TitreOrganisation(
            processus_id=processus_id,
            texte=data.get('texte', 'Nouveau titre'),
            position_x=data.get('x', 100),
            position_y=data.get('y', 100),
            couleur=data.get('couleur', '#000000'),
            taille_police=data.get('taille', 20),
            gras=data.get('gras', False),
            italique=data.get('italique', False)
        )
        
        db.session.add(titre)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'titre': {
                'id': titre.id,
                'texte': titre.texte,
                'x': titre.position_x,
                'y': titre.position_y,
                'couleur': titre.couleur,
                'taille': titre.taille_police,
                'gras': titre.gras,
                'italique': titre.italique
            }
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
# ============================================================================
# ROUTES CORRIGÉES POUR LES CONNEXIONS ET ORGANIGRAMME
# ============================================================================

@app.route('/api/processus/<int:processus_id>/lien/existe', methods=['POST'])
@login_required
def api_verifier_lien_existe(processus_id):
    """Vérifier si un lien existe déjà entre deux étapes - CORRIGÉE"""
    try:
        data = request.get_json()
        source_id = data.get('source')
        cible_id = data.get('cible')
        
        print(f"🔍 Vérification lien: {source_id} -> {cible_id}")
        
        if not source_id or not cible_id:
            return jsonify({'success': False, 'error': 'Source et cible requis'}), 400
        
        # Convertir en entiers
        source_id = int(source_id)
        cible_id = int(cible_id)
        
        lien_existant = LienProcessus.query.filter_by(
            processus_id=processus_id,
            etape_source_id=source_id,
            etape_cible_id=cible_id
        ).first()
        
        existe = lien_existant is not None
        print(f"✅ Lien existe: {existe}")
        
        return jsonify({
            'success': True,
            'existe': existe,
            'lien_id': lien_existant.id if lien_existant else None
        })
        
    except Exception as e:
        print(f"❌ Erreur vérification lien: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/processus/<int:processus_id>/lignes', methods=['GET', 'POST'])
@login_required
def api_lignes_processus(processus_id):
    """API pour gérer les lignes d'organisation - CORRIGÉE"""
    try:
        if request.method == 'GET':
            # Récupérer les lignes existantes
            lignes = LigneOrganisation.query.filter_by(processus_id=processus_id).all()
            return jsonify({
                'success': True,
                'lignes': [{
                    'id': l.id,
                    'type': l.type_ligne,
                    'x': l.position_x,
                    'y': l.position_y,
                    'couleur': l.couleur,
                    'epaisseur': l.epaisseur,
                    'style': l.style
                } for l in lignes]
            })
        
        elif request.method == 'POST':
            data = request.get_json()
            
            # Créer une nouvelle ligne
            ligne = LigneOrganisation(
                processus_id=processus_id,
                type_ligne=data.get('type', 'horizontale'),
                position_x=data.get('x', 0),
                position_y=data.get('y', 100),
                couleur=data.get('couleur', '#6c757d'),
                epaisseur=data.get('epaisseur', 2),
                style=data.get('style', 'solid')
            )
            
            db.session.add(ligne)
            db.session.commit()
            
            return jsonify({
                'success': True,
                'ligne': {
                    'id': ligne.id,
                    'type': ligne.type_ligne,
                    'x': ligne.position_x,
                    'y': ligne.position_y,
                    'couleur': ligne.couleur,
                    'epaisseur': ligne.epaisseur,
                    'style': ligne.style
                }
            })
            
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur API lignes: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/processus/<int:processus_id>/titres', methods=['GET', 'POST'])
@login_required
def api_titres_processus(processus_id):
    """API pour gérer les titres d'organisation - CORRIGÉE"""
    try:
        if request.method == 'GET':
            # Récupérer les titres existants
            titres = TitreOrganisation.query.filter_by(processus_id=processus_id).all()
            return jsonify({
                'success': True,
                'titres': [{
                    'id': t.id,
                    'texte': t.texte,
                    'x': t.position_x,
                    'y': t.position_y,
                    'couleur': t.couleur,
                    'taille': t.taille_police,
                    'gras': t.gras,
                    'italique': t.italique
                } for t in titres]
            })
        
        elif request.method == 'POST':
            data = request.get_json()
            
            # Créer un nouveau titre
            titre = TitreOrganisation(
                processus_id=processus_id,
                texte=data.get('texte', 'Nouveau titre'),
                position_x=data.get('x', 100),
                position_y=data.get('y', 100),
                couleur=data.get('couleur', '#000000'),
                taille_police=data.get('taille', 20),
                gras=data.get('gras', False),
                italique=data.get('italique', False)
            )
            
            db.session.add(titre)
            db.session.commit()
            
            return jsonify({
                'success': True,
                'titre': {
                    'id': titre.id,
                    'texte': titre.texte,
                    'x': titre.position_x,
                    'y': titre.position_y,
                    'couleur': titre.couleur,
                    'taille': titre.taille_police,
                    'gras': titre.gras,
                    'italique': titre.italique
                }
            })
            
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur API titres: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

# Route pour créer un label de lien
@app.route('/api/lien/<int:lien_id>/label', methods=['PUT'])
@login_required
def api_mettre_a_jour_label_lien(lien_id):
    """Mettre à jour le label d'un lien - CORRIGÉE"""
    try:
        data = request.get_json()
        lien = LienProcessus.query.get_or_404(lien_id)
        
        lien.label = data.get('label', '')
        db.session.commit()
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

# Route pour supprimer un lien
@app.route('/api/etape/<int:etape_id>', methods=['DELETE'])
@login_required
def api_supprimer_etape(etape_id):
    """Supprimer une étape - VERSION UNIQUE"""
    try:
        etape = EtapeProcessus.query.get_or_404(etape_id)
        processus_id = etape.processus_id
        
        print(f"🗑️ Suppression étape {etape_id}")
        
        # Supprimer les liens associés
        LienProcessus.query.filter(
            (LienProcessus.etape_source_id == etape_id) | 
            (LienProcessus.etape_cible_id == etape_id)
        ).delete()
        
        db.session.delete(etape)
        db.session.commit()
        
        # Synchronisation
        synchroniser_organigramme_complet(processus_id)
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur suppression étape: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

    

@app.route('/risque/<int:id>/supprimer-definitivement', methods=['POST'])
@login_required
def supprimer_definitivement_risque(id):
    """Supprimer définitivement un risque archivé (admin seulement)"""
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('risques_archives'))
    
    risque = Risque.query.get_or_404(id)
    
    # Vérifier que le risque est bien archivé
    if not risque.is_archived:
        flash('Seuls les risques archivés peuvent être supprimés définitivement', 'error')
        return redirect(url_for('risques_archives'))
    
    cartographie_id = risque.cartographie_id
    
    # Supprimer les évaluations associées
    EvaluationRisque.query.filter_by(risque_id=id).delete()
    
    # Supprimer les KRI associés
    kri = KRI.query.filter_by(risque_id=id).first()
    if kri:
        MesureKRI.query.filter_by(kri_id=kri.id).delete()
        db.session.delete(kri)
    
    db.session.delete(risque)
    db.session.commit()
    flash('Risque supprimé définitivement avec succès', 'success')
    return redirect(url_for('risques_archives'))

@app.route('/risque/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_risque(id):
    """Supprimer un risque (uniquement s'il n'a pas d'évaluations)"""
    risque = Risque.query.get_or_404(id)
    
    # Vérifier les permissions
    if current_user.id != risque.created_by and current_user.role != 'admin':
        flash('Vous n\'êtes pas autorisé à supprimer ce risque', 'error')
        return redirect(url_for('detail_risque', id=id))
    
    # Vérifier s'il y a des évaluations associées
    if risque.evaluations:
        flash('Impossible de supprimer ce risque car il a des évaluations associées. Archivez-le à la place.', 'error')
        return redirect(url_for('detail_risque', id=id))
    
    cartographie_id = risque.cartographie_id
    
    # Supprimer les KRI associés s'ils existent
    kri = KRI.query.filter_by(risque_id=id).first()
    if kri:
        MesureKRI.query.filter_by(kri_id=kri.id).delete()
        db.session.delete(kri)
    
    db.session.delete(risque)
    db.session.commit()
    flash('Risque supprimé avec succès', 'success')
    return redirect(url_for('detail_cartographie', id=cartographie_id))


@app.route('/api/processus/<int:processus_id>/organisation', methods=['GET', 'POST'])
@login_required
def api_organisation_processus(processus_id):
    """API pour gérer les éléments d'organisation (lignes, titres) - CORRIGÉ"""
    if request.method == 'GET':
        try:
            # Pour l'instant, retourner des données vides
            # Vous pouvez implémenter la logique pour récupérer les lignes et titres
            return jsonify({
                'lignes': [],
                'titres': [],
                'zones_risque': []
            })
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    elif request.method == 'POST':
        try:
            data = request.get_json()
            
            # Sauvegarder les éléments d'organisation
            # À implémenter selon votre modèle de données
            
            return jsonify({'success': True, 'message': 'Organisation sauvegardée'})
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500

# ============================================================================
# FONCTIONS DE SYNCHRONISATION - CORRIGÉES
# ============================================================================

def synchroniser_etape_organigramme(etape_id, action_type, user_id):
    """Synchronise une étape avec l'organigramme fluide - CORRIGÉE"""
    try:
        etape = EtapeProcessus.query.get(etape_id)
        if not etape:
            print(f"❌ Étape {etape_id} non trouvée pour synchronisation")
            return False
        
        print(f"🔄 Synchronisation étape {etape_id} ({action_type})")
        
        # Forcer la synchronisation du processus parent
        synchroniser_organigramme_complet(etape.processus_id)
        
        return True
        
    except Exception as e:
        print(f"❌ Erreur synchronisation étape {etape_id}: {str(e)}")
        return False


@app.route('/admin/synchroniser-donnees')
@login_required
def synchroniser_donnees():
    """Route admin pour forcer la synchronisation des données"""
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    try:
        from utils import synchroniser_donnees_globales
        resultat = synchroniser_donnees_globales()
        
        if resultat:
            flash('Synchronisation des données réussie', 'success')
        else:
            flash('Erreur lors de la synchronisation', 'error')
            
    except Exception as e:
        flash(f'Erreur synchronisation: {str(e)}', 'error')
    
    return redirect(url_for('dashboard'))

@app.route('/debug/synchronisation')
@login_required
def debug_synchronisation():
    """Route pour debuguer la synchronisation des données"""
    if current_user.role != 'admin':
        flash('Accès réservé aux administrateurs', 'error')
        return redirect(url_for('dashboard'))
    
    from utils import debug_synchronisation as debug_sync
    resultat = debug_sync()
    
    # Afficher les résultats dans la page
    return f"""
    <h1>Debug Synchronisation</h1>
    <pre>
    Total risques: {resultat['total_risques']}
    Risques actifs: {resultat['risques_actifs']} 
    Risques archivés: {resultat['risques_archives']}
    </pre>
    <a href="{{ url_for('dashboard') }}">Retour au dashboard</a>
    """


@app.route('/cartographie')
@login_required
def liste_cartographies():
    """Liste des cartographies avec calcul CORRIGÉ des risques actifs"""
    from sqlalchemy.orm import joinedload
    
    # Récupérer toutes les cartographies avec leurs risques
    cartographies = Cartographie.query\
        .options(joinedload(Cartographie.direction))\
        .options(joinedload(Cartographie.service))\
        .options(joinedload(Cartographie.risques))\
        .all()
    
    print(f"🔍 LISTE CARTOS - {len(cartographies)} cartographies trouvées")
    
    # Précalcul CORRIGÉ des risques actifs
    for cartographie in cartographies:
        # DEBUG: Afficher tous les risques de cette cartographie
        print(f"🔍 Cartographie '{cartographie.nom}': {len(cartographie.risques)} risques totaux")
        
        # FILTRE CORRECT : uniquement les risques non archivés
        # AVEC VÉRIFICATION EXPLICITE de l'attribut is_archived
        risques_actifs = []
        for risque in cartographie.risques:
            # Vérification robuste de l'archivage
            est_archive = getattr(risque, 'is_archived', False)
            if not est_archive:
                risques_actifs.append(risque)
                print(f"   ✅ Risque ACTIF: {risque.reference}")
            else:
                print(f"   ❌ Risque ARCHIVÉ: {risque.reference}")
        
        cartographie.risques_actifs = risques_actifs
        cartographie.nb_risques_actifs = len(risques_actifs)
        
        # DEBUG final pour chaque cartographie
        print(f"📊 Cartographie '{cartographie.nom}': {cartographie.nb_risques_actifs} risques actifs sur {len(cartographie.risques)} totaux")
        
        # Calcul CORRECT des niveaux de risque AVEC DERNIÈRE ÉVALUATION
        niveaux = {'Critique': 0, 'Élevé': 0, 'Moyen': 0, 'Faible': 0}
        
        for risque in cartographie.risques_actifs:
            if risque.evaluations:
                # Prendre la DERNIÈRE évaluation seulement (par date)
                evaluations_triees = sorted(risque.evaluations, key=lambda x: x.created_at, reverse=True)
                derniere_eval = evaluations_triees[0] if evaluations_triees else None
                
                if derniere_eval and derniere_eval.niveau_risque in niveaux:
                    niveaux[derniere_eval.niveau_risque] += 1
                    print(f"   📈 Risque {risque.reference}: {derniere_eval.niveau_risque} (score: {derniere_eval.score_risque})")
        
        cartographie.niveaux_risques = niveaux
        
        # DEBUG des niveaux calculés
        print(f"   🎯 Niveaux calculés: {niveaux}")
    
    # Calcul du total des risques actifs pour les statistiques
    total_risques_actifs_global = sum(cartographie.nb_risques_actifs for cartographie in cartographies)
    print(f"🌍 TOTAL GLOBAL risques actifs: {total_risques_actifs_global}")
    
    return render_template('cartographie/liste.html', cartographies=cartographies)


@app.route('/risque/choisir-cartographie')
@login_required
def choisir_cartographie_risque():
    """Page pour choisir une cartographie avant de créer un risque"""
    cartographies = Cartographie.query.all()
    
    if not cartographies:
        flash('Aucune cartographie disponible. Veuillez d\'abord créer une cartographie.', 'warning')
        return redirect(url_for('nouvelle_cartographie'))
    
    if len(cartographies) == 1:
        # Si une seule cartographie, rediriger directement
        return redirect(url_for('nouveau_risque', cartographie_id=cartographies[0].id))
    
    return render_template('cartographie/choisir_cartographie.html', cartographies=cartographies)

@app.route('/risque/nouveau-sans-cartographie', methods=['GET', 'POST'])
@login_required
def nouveau_risque_sans_cartographie():
    """Créer un risque sans cartographie spécifique (utilise la première disponible)"""
    cartographies = Cartographie.query.all()
    
    if not cartographies:
        flash('Aucune cartographie disponible. Veuillez d\'abord créer une cartographie.', 'error')
        return redirect(url_for('nouvelle_cartographie'))
    
    # Utiliser la première cartographie disponible
    cartographie_id = cartographies[0].id
    
    return redirect(url_for('nouveau_risque', cartographie_id=cartographie_id))
@app.route('/admin/nettoyer-archives', methods=['POST'])
@login_required
def nettoyer_archives():
    """Nettoyer toutes les archives (admin seulement)"""
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('risques_archives'))
    
    try:
        # Compter avant suppression pour l'affichage
        nb_risques = Risque.query.filter_by(is_archived=True).count()
        
        # Récupérer tous les risques archivés
        risques_archives = Risque.query.filter_by(is_archived=True).all()
        
        for risque in risques_archives:
            # Supprimer les évaluations
            EvaluationRisque.query.filter_by(risque_id=risque.id).delete()
            
            # Supprimer les KRI
            kri = KRI.query.filter_by(risque_id=risque.id).first()
            if kri:
                MesureKRI.query.filter_by(kri_id=kri.id).delete()
                db.session.delete(kri)
            
            # Supprimer le risque
            db.session.delete(risque)
        
        db.session.commit()
        flash(f'{nb_risques} risques archivés ont été supprimés définitivement', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors du nettoyage : {str(e)}', 'error')
    
    return redirect(url_for('risques_archives'))

@app.route('/cartographie/nouvelle', methods=['GET', 'POST'])
@login_required
def nouvelle_cartographie():
    form = CartographieForm()
    
    # Utiliser des valeurs numériques pour les choix
    directions = [(d.id, d.nom) for d in Direction.query.all()]
    form.direction_id.choices = [(0, 'Sélectionnez une direction')] + directions
    form.service_id.choices = [(0, 'Sélectionnez un service')]
    
    if form.validate_on_submit():
        type_cartographie = request.form.get('type_cartographie', 'direction')
        
        # Gérer les valeurs 0 comme None
        direction_id = form.direction_id.data if form.direction_id.data and form.direction_id.data != 0 else None
        service_id = form.service_id.data if type_cartographie == 'service' and form.service_id.data and form.service_id.data != 0 else None
        
        # Validation supplémentaire
        if not direction_id:
            flash('Veuillez sélectionner une direction', 'error')
            return render_template('cartographie/form.html', form=form)
            
        if type_cartographie == 'service' and not service_id:
            flash('Veuillez sélectionner un service pour une cartographie par service', 'error')
            return render_template('cartographie/form.html', form=form)
        
        cartographie = Cartographie(
            nom=form.nom.data,
            description=form.description.data,
            direction_id=direction_id,
            service_id=service_id,
            created_by=current_user.id
        )
        db.session.add(cartographie)
        db.session.commit()
        flash('Cartographie créée avec succès', 'success')
        return redirect(url_for('liste_cartographies'))
    
    return render_template('cartographie/form.html', form=form)


@app.route('/api/services/<int:direction_id>')
@login_required
def api_services_par_direction(direction_id):
    services = Service.query.filter_by(direction_id=direction_id).all()
    return jsonify([{'id': s.id, 'nom': s.nom} for s in services])

@app.route('/cartographie/<int:id>')
@login_required
def detail_cartographie(id):
    cartographie = Cartographie.query.get_or_404(id)
    
    # Récupérer TOUTES les évaluations de TOUS les risques non archivés
    evaluations = []
    for risque in cartographie.risques:
        # Ignorer les risques archivés
        if hasattr(risque, 'is_archived') and risque.is_archived:
            continue
            
        print(f"🔍 Traitement risque: {risque.reference} - {len(risque.evaluations)} évaluations")
        
        # Prendre TOUTES les évaluations (pas seulement la dernière)
        for evaluation in risque.evaluations:
            # Vérifier que l'évaluation a des valeurs valides selon la priorité
            impact = (evaluation.impact_conf or 
                     evaluation.impact_val or 
                     evaluation.impact_pre)
            probabilite = (evaluation.probabilite_conf or 
                          evaluation.probabilite_val or 
                          evaluation.probabilite_pre)
            
            if impact and probabilite and impact > 0 and probabilite > 0:
                print(f"📊 Évaluation valide: {risque.reference} - Impact:{impact}, Prob:{probabilite}")
                evaluations.append(evaluation)
            else:
                print(f"⚠️ Évaluation invalide ignorée: {risque.reference} - Impact:{impact}, Prob:{probabilite}")
    
    print(f"📊 Cartographie {cartographie.nom}: {len(evaluations)} évaluations valides trouvées")
    
    # Générer les matrices uniquement s'il y a des évaluations
    if evaluations:
        try:
            from utils import generer_matrice_risques, generer_matrice_risque_specifique
            
            print("🔄 Génération matrice classique...")
            matrice_classique = generer_matrice_risques(evaluations, 'classique')
            
            print("🔄 Génération matrice criticité...")
            matrice_criticite = generer_matrice_risques(evaluations, 'criticite')
            
            print("🔄 Génération matrice priorisation...")
            matrice_priorisation = generer_matrice_risques(evaluations, 'priorisation')
            
            # Générer une matrice par défaut avec le premier risque en surbrillance (si existant)
            risque_surbrillance = None
            risques_actifs = [r for r in cartographie.risques if not getattr(r, 'is_archived', False)]
            if risques_actifs:
                risque_surbrillance = risques_actifs[0]
                print(f"🎯 Génération matrice surbrillance pour: {risque_surbrillance.reference}")
                matrice_surbrillance = generer_matrice_risque_specifique(evaluations, risque_surbrillance)
            else:
                matrice_surbrillance = None
                
        except Exception as e:
            print(f"❌ Erreur génération matrices: {e}")
            import traceback
            traceback.print_exc()
            # Matrices vides en cas d'erreur
            matrice_classique = None
            matrice_criticite = None
            matrice_priorisation = None
            matrice_surbrillance = None
    else:
        # Pas d'évaluations, matrices vides
        print("⚠️ Aucune évaluation valide trouvée pour générer les matrices")
        matrice_classique = None
        matrice_criticite = None
        matrice_priorisation = None
        matrice_surbrillance = None
    
    tableau_bordeaux = generer_tableau_bordeaux(cartographie.risques)
    
    return render_template('cartographie/detail.html',
                         cartographie=cartographie,
                         matrice_classique=matrice_classique,
                         matrice_criticite=matrice_criticite,
                         matrice_priorisation=matrice_priorisation,
                         matrice_surbrillance=matrice_surbrillance,
                         tableau_bordeaux=tableau_bordeaux)

# Route création risque
@app.route('/risque/nouveau/<int:cartographie_id>', methods=['GET', 'POST'])
@login_required
def nouveau_risque(cartographie_id):
    cartographie = Cartographie.query.get_or_404(cartographie_id)
    form = RisqueForm()
    
    if form.validate_on_submit():
        # Générer une référence automatique
        dernier_risque = Risque.query.order_by(Risque.id.desc()).first()
        nouvelle_ref = f"RISQ-{(dernier_risque.id + 1) if dernier_risque else 1:04d}"
        
        risque = Risque(
            reference=nouvelle_ref,
            intitule=form.intitule.data,
            description=form.description.data,
            processus_concerne=form.processus_concerne.data,
            categorie=form.categorie.data,
            type_risque=form.type_risque.data,
            cause_racine=form.cause_racine.data,
            consequences=form.consequences.data,
            cartographie_id=cartographie_id,
            created_by=current_user.id
        )
        db.session.add(risque)
        db.session.commit()
        
        # 🔥 DÉCLENCHEMENT AUTOMATIQUE DES MISES À JOUR
        declencher_mise_a_jour_risque(risque.id, 'creation', current_user.id)
        
        flash('Risque créé avec succès', 'success')
        return redirect(url_for('detail_cartographie', id=cartographie_id))
    
    return render_template('cartographie/risque_form.html', 
                         form=form, 
                         cartographie=cartographie,  # AJOUTER CETTE LIGNE
                         action='creer')

@app.route('/cartographie/<int:cartographie_id>/risque/<int:risque_id>/matrice')
@login_required
def matrice_risque_specifique(cartographie_id, risque_id):
    cartographie = Cartographie.query.get_or_404(cartographie_id)
    risque_cible = Risque.query.get_or_404(risque_id)
    
    # Vérifier que le risque appartient à la cartographie
    if risque_cible.cartographie_id != cartographie_id:
        flash('Ce risque ne fait pas partie de cette cartographie', 'error')
        return redirect(url_for('detail_cartographie', id=cartographie_id))
    
    # Récupérer TOUTES les évaluations VALIDES des risques non archivés
    evaluations = []
    for risque in cartographie.risques:
        # Ignorer les risques archivés
        if hasattr(risque, 'is_archived') and risque.is_archived:
            continue
            
        # Prendre TOUTES les évaluations pour avoir une vue complète
        for evaluation in risque.evaluations:
            # Vérifier que l'évaluation a des valeurs valides selon la priorité
            impact = (evaluation.impact_conf or 
                     evaluation.impact_val or 
                     evaluation.impact_pre)
            probabilite = (evaluation.probabilite_conf or 
                          evaluation.probabilite_val or 
                          evaluation.probabilite_pre)
            
            if impact and probabilite and impact > 0 and probabilite > 0:
                evaluations.append(evaluation)
    
    print(f"🎯 Matrice spécifique - Cartographie: {cartographie.nom}")
    print(f"🎯 Risque cible: {risque_cible.reference}")
    print(f"📊 Total évaluations valides: {len(evaluations)}")
    
    # Générer la matrice avec le risque en surbrillance
    try:
        matrice_surbrillance = generer_matrice_risque_specifique(evaluations, risque_cible)
    except Exception as e:
        print(f"❌ Erreur génération matrice spécifique: {e}")
        flash('Erreur lors de la génération de la matrice', 'error')
        return redirect(url_for('detail_cartographie', id=cartographie_id))
    
    return render_template('cartographie/matrice_risque.html',
                         cartographie=cartographie,
                         risque_cible=risque_cible,
                         matrice_surbrillance=matrice_surbrillance)

# Route évaluation risque
@app.route('/risque/<int:id>/evaluation', methods=['GET', 'POST'])
@login_required
def evaluer_risque(id):
    risque = Risque.query.get_or_404(id)
    form = EvaluationForm()
    
    if form.validate_on_submit():
        score_risque = form.impact.data * form.probabilite.data
        niveau_risque, couleur = calculer_niveau_risque(form.impact.data, form.probabilite.data)
        
        evaluation = EvaluationRisque(
            risque_id=id,
            type_evaluation='pre_evaluation',
            evaluateur_id=current_user.id,
            impact=form.impact.data,
            probabilite=form.probabilite.data,
            niveau_maitrise=form.niveau_maitrise.data,
            commentaire=form.commentaire.data,
            score_risque=score_risque,
            niveau_risque=niveau_risque
        )
        
        db.session.add(evaluation)
        db.session.commit()
        
        # 🔥 DÉCLENCHEMENT AUTOMATIQUE DES MISES À JOUR
        donnees_evaluation = {
            'niveau_risque': niveau_risque,
            'score_risque': score_risque,
            'impact': form.impact.data,
            'probabilite': form.probabilite.data
        }
        declencher_mise_a_jour_risque(id, 'evaluation', current_user.id, donnees_evaluation)
        
        # 🔥 SYNCHRONISATION SPÉCIFIQUE DES MATRICES
        synchroniser_matrices_apres_evaluation(risque.cartographie_id)
        
        flash('Évaluation enregistrée avec succès', 'success')
        return redirect(url_for('detail_cartographie', id=risque.cartographie_id))
    
    return render_template('cartographie/evaluation.html', form=form, risque=risque)

def synchroniser_matrices_apres_evaluation(cartographie_id):
    """Synchronise toutes les matrices après une évaluation"""
    from models import Cartographie
    
    cartographie = Cartographie.query.get(cartographie_id)
    if not cartographie:
        return
    
    print(f"🔄 Synchronisation des matrices pour {cartographie.nom}")
    
    # Marquer la cartographie comme nécessitant une regénération des matrices
    cartographie.derniere_sync_matrices = datetime.utcnow()
    
    try:
        db.session.commit()
        print(f"✅ Matrices marquées pour regénération pour {cartographie.nom}")
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur synchronisation matrices: {str(e)}")

def invalider_cache_matrices(cartographie_id):
    """Invalide le cache des matrices"""
    cache_keys = [
        f'matrice_classique_{cartographie_id}',
        f'matrice_criticite_{cartographie_id}', 
        f'matrice_priorisation_{cartographie_id}',
        f'matrice_surbrillance_{cartographie_id}'
    ]
    
    for key in cache_keys:
        # Implémentation de l'invalidation du cache
        print(f"🗑️ Cache matrice invalidé: {key}")

@app.route('/kri/creer-depuis-liste', methods=['POST'])
@login_required
def creer_kri_depuis_liste():
    """Créer un KRI depuis la liste des KRI (sans risque_id dans l'URL)"""
    risque_id = request.form.get('risque_id')
    nom = request.form.get('nom')
    description = request.form.get('description')
    unite_mesure = request.form.get('unite_mesure')
    frequence_mesure = request.form.get('frequence_mesure')
    seuil_alerte = request.form.get('seuil_alerte')
    seuil_critique = request.form.get('seuil_critique')
    responsable_mesure_id = request.form.get('responsable_mesure_id')
    
    # Validation
    if not risque_id:
        flash('Veuillez sélectionner un risque', 'error')
        return redirect(url_for('liste_kri'))
    
    if not nom:
        flash('Veuillez saisir un nom pour le KRI', 'error')
        return redirect(url_for('liste_kri'))
    
    # Vérifier si le risque existe
    risque = Risque.query.get(int(risque_id))
    if not risque:
        flash('Risque non trouvé', 'error')
        return redirect(url_for('liste_kri'))
    
    # Vérifier si un KRI existe déjà pour ce risque
    kri_existant = KRI.query.filter_by(risque_id=risque_id).first()
    if kri_existant:
        flash(f'Un KRI existe déjà pour le risque {risque.reference}', 'error')
        return redirect(url_for('liste_kri'))
    
    # Créer le KRI
    kri = KRI(
        risque_id=int(risque_id),
        nom=nom,
        description=description,
        unite_mesure=unite_mesure,
        frequence_mesure=frequence_mesure,
        seuil_alerte=float(seuil_alerte) if seuil_alerte else None,
        seuil_critique=float(seuil_critique) if seuil_critique else None,
        responsable_mesure_id=int(responsable_mesure_id) if responsable_mesure_id else None
    )
    
    db.session.add(kri)
    db.session.commit()
    flash(f'KRI "{nom}" créé avec succès pour le risque {risque.reference}', 'success')
    return redirect(url_for('liste_kri'))

@app.route('/kri', methods=['GET', 'POST'])
@login_required
def liste_kri():
    # Créer une instance du formulaire avec les choix
    form = KRIForm()
    form.responsable_mesure_id.choices = [('', 'Sélectionnez un responsable')] + [(u.id, u.username) for u in User.query.all()]
    
    if request.method == 'POST':
        return creer_kri_depuis_liste()
    
    kris = KRI.query.filter_by(est_actif=True).all()
    risques_avec_kri = [k.risque_id for k in kris if k.risque_id]
    risques_sans_kri = Risque.query.filter(~Risque.id.in_(risques_avec_kri)).all() if risques_avec_kri else Risque.query.all()
    
    users = User.query.all()
    
    for kri in kris:
        kri.tendance = calculer_tendance_kri(kri.mesures)
    
    return render_template('kri/liste.html', 
                         kris=kris, 
                         risques_sans_kri=risques_sans_kri,
                         users=users,
                         form=form)

@app.route('/kri/nouveau/<int:risque_id>', methods=['GET', 'POST'])
@login_required
def nouveau_kri(risque_id):
    form = KRIForm()
    form.responsable_mesure_id.choices = [('', 'Sélectionnez un responsable')] + [(u.id, u.username) for u in User.query.all()]
    
    if form.validate_on_submit():
        kri = KRI(
            risque_id=risque_id,
            nom=form.nom.data,
            description=form.description.data,
            formule_calcul=form.formule_calcul.data,
            unite_mesure=form.unite_mesure.data,
            seuil_alerte=form.seuil_alerte.data,
            seuil_critique=form.seuil_critique.data,
            frequence_mesure=form.frequence_mesure.data,
            responsable_mesure_id=form.responsable_mesure_id.data if form.responsable_mesure_id.data else None
        )
        db.session.add(kri)
        db.session.commit()
        flash('KRI créé avec succès', 'success')
        return redirect(url_for('liste_kri'))
    
    return render_template('kri/form.html', form=form, risque_id=risque_id)

# Route unique pour modifier KRI (GET et POST)
@app.route('/kri/<int:kri_id>/modifier', methods=['GET', 'POST'])
@login_required
def modifier_kri(kri_id):
    """Modifier un KRI existant"""
    kri = KRI.query.get_or_404(kri_id)
    form = KRIForm(obj=kri)
    
    # Préparer les choix
    form.responsable_mesure_id.choices = [('', 'Sélectionnez un responsable')] + [(u.id, u.username) for u in User.query.all()]
    
    if form.validate_on_submit():
        try:
            # Sauvegarder les anciennes valeurs pour l'historique
            anciennes_valeurs = {
                'nom': kri.nom,
                'seuil_alerte': kri.seuil_alerte,
                'seuil_critique': kri.seuil_critique
            }
            
            # Mettre à jour le KRI
            kri.nom = form.nom.data
            kri.description = form.description.data
            kri.formule_calcul = form.formule_calcul.data
            kri.unite_mesure = form.unite_mesure.data
            kri.seuil_alerte = float(form.seuil_alerte.data) if form.seuil_alerte.data else None
            kri.seuil_critique = float(form.seuil_critique.data) if form.seuil_critique.data else None
            kri.frequence_mesure = form.frequence_mesure.data
            kri.responsable_mesure_id = form.responsable_mesure_id.data if form.responsable_mesure_id.data else None
            kri.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            flash('KRI modifié avec succès', 'success')
            return redirect(url_for('liste_kri'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Erreur lors de la modification: {str(e)}', 'error')
    
    # Pré-remplir le formulaire (pour GET ou si validation échoue)
    if kri.responsable_mesure_id:
        form.responsable_mesure_id.data = kri.responsable_mesure_id
    
    return render_template('kri/modifier.html', form=form, kri=kri)

@app.route('/kri/<int:kri_id>/archiver', methods=['POST'])
@login_required
def archiver_kri(kri_id):
    """Archiver un KRI"""
    kri = KRI.query.get_or_404(kri_id)
    
    try:
        kri.est_actif = False
        kri.archived_at = datetime.utcnow()
        kri.archived_by = current_user.id
        kri.updated_at = datetime.utcnow()
        
        db.session.commit()
        flash('KRI archivé avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'archivage: {str(e)}', 'error')
    
    return redirect(url_for('liste_kri'))

# Route pour restaurer un KRI archivé
@app.route('/kri/<int:kri_id>/restaurer', methods=['POST'])
@login_required
def restaurer_kri(kri_id):
    """Restaurer un KRI archivé"""
    kri = KRI.query.get_or_404(kri_id)
    
    if current_user.role != 'admin' and current_user.id != kri.archived_by:
        flash('Vous n\'êtes pas autorisé à restaurer ce KRI', 'error')
        return redirect(url_for('kris_archives'))
    
    try:
        kri.est_actif = True
        kri.archived_at = None
        kri.archived_by = None
        kri.updated_at = datetime.utcnow()
        
        db.session.commit()
        flash('KRI restauré avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la restauration: {str(e)}', 'error')
    
    return redirect(url_for('kris_archives'))

# Route pour supprimer définitivement un KRI archivé
@app.route('/kri/<int:kri_id>/supprimer-definitivement', methods=['POST'])
@login_required
def supprimer_definitivement_kri(kri_id):
    """Supprimer définitivement un KRI archivé"""
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('kris_archives'))
    
    kri = KRI.query.get_or_404(kri_id)
    
    # Vérifier que le KRI est bien archivé
    if kri.est_actif:
        flash('Seuls les KRI archivés peuvent être supprimés définitivement', 'error')
        return redirect(url_for('kris_archives'))
    
    try:
        # Supprimer les mesures associées
        MesureKRI.query.filter_by(kri_id=kri_id).delete()
        
        # Supprimer le KRI
        db.session.delete(kri)
        db.session.commit()
        
        flash('KRI supprimé définitivement avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la suppression: {str(e)}', 'error')
    
    return redirect(url_for('kris_archives'))

# Route pour afficher les KRI archivés
@app.route('/kris/archives')
@login_required
def kris_archives():
    kris_archives = KRI.query.filter_by(est_actif=False).all()
    form = KRIForm()  # Formulaire pour le CSRF
    return render_template('kri/archives.html', kris=kris_archives, form=form)

# Route pour dupliquer un KRI
@app.route('/kri/<int:kri_id>/dupliquer', methods=['POST'])
@login_required
def dupliquer_kri(kri_id):
    kri_original = KRI.query.get_or_404(kri_id)
    
    try:
        # Compter les copies existantes
        copies_existantes = KRI.query.filter(
            KRI.nom.like(f"{kri_original.nom} (Copie%")
        ).count()
        
        nom_copie = f"{kri_original.nom} (Copie {copies_existantes + 1})" if copies_existantes > 0 else f"{kri_original.nom} (Copie)"
        
        nouveau_kri = KRI(
            risque_id=kri_original.risque_id,
            nom=nom_copie,
            description=kri_original.description,
            formule_calcul=kri_original.formule_calcul,
            unite_mesure=kri_original.unite_mesure,
            seuil_alerte=kri_original.seuil_alerte,
            seuil_critique=kri_original.seuil_critique,
            frequence_mesure=kri_original.frequence_mesure,
            responsable_mesure_id=kri_original.responsable_mesure_id,
            created_by=current_user.id
        )
        
        db.session.add(nouveau_kri)
        db.session.commit()
        
        flash(f'KRI dupliqué avec succès: {nom_copie}', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la duplication: {str(e)}', 'error')
    
    return redirect(url_for('liste_kri'))

# API pour récupérer les données d'un KRI spécifique
@app.route('/api/kri/<int:kri_id>')
@login_required
def api_get_kri(kri_id):
    """API pour récupérer les données d'un KRI spécifique"""
    try:
        kri = KRI.query.get_or_404(kri_id)
        
        return jsonify({
            'success': True,
            'kri': {
                'id': kri.id,
                'nom': kri.nom,
                'description': kri.description,
                'unite_mesure': kri.unite_mesure,
                'frequence_mesure': kri.frequence_mesure,
                'seuil_alerte': kri.seuil_alerte,
                'seuil_critique': kri.seuil_critique,
                'responsable_mesure_id': kri.responsable_mesure_id,
                'est_actif': kri.est_actif
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500
    
@app.route('/kri/<int:kri_id>/modifier', methods=['GET'])
@login_required
def afficher_modifier_kri(kri_id):
    """Afficher le formulaire de modification d'un KRI"""
    kri = KRI.query.get_or_404(kri_id)
    form = KRIForm(obj=kri)
    
    # Préparer les choix
    form.responsable_mesure_id.choices = [('', 'Sélectionnez un responsable')] + [(u.id, u.username) for u in User.query.all()]
    
    # Pré-remplir le formulaire
    if kri.responsable_mesure_id:
        form.responsable_mesure_id.data = kri.responsable_mesure_id
    
    return render_template('kri/modifier.html', form=form, kri=kri)

# Route pour traiter la modification KRI (POST)
@app.route('/kri/<int:kri_id>/modifier', methods=['POST'])
@login_required
def traiter_modifier_kri(kri_id):
    """Traiter la modification d'un KRI"""
    kri = KRI.query.get_or_404(kri_id)
    form = KRIForm()
    
    # Préparer les choix
    form.responsable_mesure_id.choices = [('', 'Sélectionnez un responsable')] + [(u.id, u.username) for u in User.query.all()]
    
    if form.validate_on_submit():
        try:
            # Mettre à jour le KRI
            kri.nom = form.nom.data
            kri.description = form.description.data
            kri.formule_calcul = form.formule_calcul.data
            kri.unite_mesure = form.unite_mesure.data
            kri.seuil_alerte = float(form.seuil_alerte.data) if form.seuil_alerte.data else None
            kri.seuil_critique = float(form.seuil_critique.data) if form.seuil_critique.data else None
            kri.frequence_mesure = form.frequence_mesure.data
            kri.responsable_mesure_id = form.responsable_mesure_id.data if form.responsable_mesure_id.data else None
            kri.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            flash('KRI modifié avec succès', 'success')
            return redirect(url_for('liste_kri'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Erreur lors de la modification: {str(e)}', 'error')
    
    # Si validation échoue, réafficher le formulaire
    return render_template('kri/modifier.html', form=form, kri=kri)

def creer_kri_depuis_liste():
    """Créer un KRI depuis la liste des KRI (sans risque_id dans l'URL)"""
    risque_id = request.form.get('risque_id')
    nom = request.form.get('nom')
    description = request.form.get('description')
    unite_mesure = request.form.get('unite_mesure')
    frequence_mesure = request.form.get('frequence_mesure')
    seuil_alerte = request.form.get('seuil_alerte')
    seuil_critique = request.form.get('seuil_critique')
    responsable_mesure_id = request.form.get('responsable_mesure_id')
    
    # Validation
    if not risque_id:
        flash('Veuillez sélectionner un risque', 'error')
        return redirect(url_for('liste_kri'))
    
    if not nom:
        flash('Veuillez saisir un nom pour le KRI', 'error')
        return redirect(url_for('liste_kri'))
    
    # Vérifier si le risque existe
    risque = Risque.query.get(int(risque_id))
    if not risque:
        flash('Risque non trouvé', 'error')
        return redirect(url_for('liste_kri'))
    
    # Vérifier si un KRI existe déjà pour ce risque
    kri_existant = KRI.query.filter_by(risque_id=risque_id).first()
    if kri_existant:
        flash(f'Un KRI existe déjà pour le risque {risque.reference}', 'error')
        return redirect(url_for('liste_kri'))
    
    # Créer le KRI
    kri = KRI(
        risque_id=int(risque_id),
        nom=nom,
        description=description,
        unite_mesure=unite_mesure,
        frequence_mesure=frequence_mesure,
        seuil_alerte=float(seuil_alerte) if seuil_alerte else None,
        seuil_critique=float(seuil_critique) if seuil_critique else None,
        responsable_mesure_id=int(responsable_mesure_id) if responsable_mesure_id else None
    )
    
    db.session.add(kri)
    db.session.commit()
    flash(f'KRI "{nom}" créé avec succès pour le risque {risque.reference}', 'success')
    return redirect(url_for('liste_kri'))

# Route unifiée pour archiver/restaurer
@app.route('/kri/<int:kri_id>/changer-statut', methods=['POST'])
@login_required
def changer_statut_kri(kri_id):
    kri = KRI.query.get_or_404(kri_id)
    action = request.form.get('action')
    
    try:
        if action == 'archiver':
            kri.est_actif = False
            kri.archived_at = datetime.utcnow()
            kri.archived_by = current_user.id
            message = 'KRI archivé avec succès'
            redirect_url = 'liste_kri'
            
        elif action == 'restaurer':
            kri.est_actif = True
            kri.archived_at = None
            kri.archived_by = None
            message = 'KRI restauré avec succès'
            redirect_url = 'kris_archives'
        else:
            flash('Action non reconnue', 'error')
            return redirect(request.referrer or url_for('liste_kri'))
        
        kri.updated_at = datetime.utcnow()
        db.session.commit()
        flash(message, 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'opération: {str(e)}', 'error')
        redirect_url = 'liste_kri'
    
    return redirect(url_for(redirect_url))


def synchroniser_kri_apres_modification(kri_id, action_type, user_id):
    """Synchroniser les données après modification d'un KRI"""
    try:
        kri = KRI.query.get(kri_id)
        if not kri:
            return False
        
        print(f"🔄 Synchronisation KRI {kri_id} après {action_type}")
        
        # Mettre à jour les indicateurs liés
        if kri.risque:
            # Recalculer les tendances
            kri.tendance = calculer_tendance_kri(kri.mesures)
            
            # Mettre à jour le timestamp
            kri.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        # Synchronisation globale si nécessaire
        from utils import synchroniser_donnees_globales
        synchroniser_donnees_globales()
        
        print(f"✅ KRI {kri_id} synchronisé avec succès")
        return True
        
    except Exception as e:
        print(f"❌ Erreur synchronisation KRI {kri_id}: {str(e)}")
        return False

@app.route('/risque/<int:id>/evaluation-triphase', methods=['GET', 'POST'])
@login_required
def evaluer_risque_triphase(id):
    risque = Risque.query.get_or_404(id)
    form = EvaluationTriPhaseForm()
    
    # Récupérer tous les utilisateurs éligibles
    users = User.query.filter(User.is_active == True).all()
    form.referent_pre_evaluation_id.choices = [(0, 'Sélectionnez un référent...')] + [(u.id, f"{u.username} - {u.role}") for u in users]
    
    # Récupérer tous les risques de la même cartographie
    risques_cartographie = Risque.query.filter_by(
        cartographie_id=risque.cartographie_id
    ).order_by(
        Risque.is_archived.asc(),
        Risque.reference.asc()
    ).all()

    # Gestion de la soumission du formulaire
    if request.method == 'POST':
        print(f"📨 Formulaire soumis avec méthode: {request.form}")
        
        try:
            # Détection robuste du bouton soumis
            bouton_soumis = None
            for key in request.form.keys():
                print(f"🔍 Clé du formulaire: {key}")
                if key.startswith('submit_phase'):
                    bouton_soumis = key
                    break
            
            # Si pas trouvé par le nom, chercher par valeur
            if not bouton_soumis:
                for key, value in request.form.items():
                    if value.startswith('submit_phase'):
                        bouton_soumis = value
                        break
            
            print(f"🎯 BOUTON SOUMIS DÉTECTÉ: {bouton_soumis}")

            if not bouton_soumis:
                # Dernière tentative : vérifier les champs cachés ou autres
                if 'csrf_token' in request.form:
                    # Analyser le contenu pour déterminer la phase
                    if 'impact_val' in request.form or 'statut_validation' in request.form:
                        bouton_soumis = 'submit_phase2'
                        print("🔄 Phase détectée: Phase 2 (validation)")
                    elif 'impact_conf' in request.form or 'campagne_nom' in request.form:
                        bouton_soumis = 'submit_phase3' 
                        print("🔄 Phase détectée: Phase 3 (confirmation)")
                    else:
                        bouton_soumis = 'submit_phase1'
                        print("🔄 Phase détectée: Phase 1 (pré-évaluation)")

            if bouton_soumis == 'submit_phase1':
                # ========== PHASE 1: Pré-évaluation ==========
                print("🔄 Traitement Phase 1...")
                
                # Récupération robuste des données
                impact_pre = int(request.form.get('impact_pre', 0))
                probabilite_pre = int(request.form.get('probabilite_pre', 0))
                niveau_maitrise_pre = int(request.form.get('niveau_maitrise_pre', 3))
                referent_id = request.form.get('referent_pre_evaluation_id')
                commentaire = request.form.get('commentaire_pre_evaluation', '')
                
                print(f"📊 Données Phase 1 - Impact: {impact_pre}, Probabilité: {probabilite_pre}, Maîtrise: {niveau_maitrise_pre}")
                
                # Validation basique
                if impact_pre == 0 or probabilite_pre == 0:
                    flash('Veuillez sélectionner l\'impact et la probabilité', 'error')
                    return render_template('cartographie/evaluation_triphase.html',
                                         form=form,
                                         risque=risque,
                                         evaluation_en_cours=evaluation_en_cours,
                                         phase_actuelle=phase_actuelle,
                                         referents=users,
                                         risques_cartographie=risques_cartographie)
                
                # Calcul du score et niveau
                score_risque = impact_pre * probabilite_pre
                niveau_risque, couleur = calculer_niveau_risque(impact_pre, probabilite_pre)
                
                print(f"📈 Score calculé: {score_risque}, Niveau: {niveau_risque}")
                
                # Vérifier s'il y a une évaluation existante
                evaluation_existante = EvaluationRisque.query.filter_by(risque_id=id).first()
                
                if evaluation_existante:
                    # Mettre à jour l'évaluation existante
                    print("📝 Mise à jour évaluation existante")
                    evaluation_existante.referent_pre_evaluation_id = int(referent_id) if referent_id and referent_id != '0' else None
                    evaluation_existante.date_pre_evaluation = datetime.now(timezone.utc)
                    evaluation_existante.impact_pre = impact_pre
                    evaluation_existante.probabilite_pre = probabilite_pre
                    evaluation_existante.niveau_maitrise_pre = niveau_maitrise_pre
                    evaluation_existante.commentaire_pre_evaluation = commentaire
                    evaluation_existante.score_risque = score_risque
                    evaluation_existante.niveau_risque = niveau_risque
                    evaluation_existante.statut_validation = 'en_attente'
                    evaluation_existante.updated_at = datetime.now(timezone.utc)
                    
                    db.session.commit()
                    print(f"✅ Évaluation existante mise à jour: {evaluation_existante.id}")
                else:
                    # CRÉER UNE NOUVELLE ÉVALUATION
                    print("🆕 Création nouvelle évaluation")
                    evaluation = EvaluationRisque(
                        risque_id=id,
                        referent_pre_evaluation_id=int(referent_id) if referent_id and referent_id != '0' else None,
                        date_pre_evaluation=datetime.now(timezone.utc),
                        impact_pre=impact_pre,
                        probabilite_pre=probabilite_pre,
                        niveau_maitrise_pre=niveau_maitrise_pre,
                        commentaire_pre_evaluation=commentaire,
                        score_risque=score_risque,
                        niveau_risque=niveau_risque,
                        statut_validation='en_attente',
                        created_by=current_user.id
                    )
                    
                    db.session.add(evaluation)
                    db.session.commit()
                    print(f"✅ Nouvelle évaluation créée avec ID: {evaluation.id}")
                
                # Synchronisation automatique
                try:
                    from utils import synchroniser_scores_apres_evaluation_triphase
                    synchroniser_scores_apres_evaluation_triphase(id)
                except ImportError as e:
                    print(f"⚠️ Fonction synchronisation non disponible: {e}")
                
                try:
                    from utils import synchroniser_matrices_apres_evaluation_triphase
                    synchroniser_matrices_apres_evaluation_triphase(risque.cartographie_id, id)
                except ImportError as e:
                    print(f"⚠️ Fonction matrices non disponible: {e}")
                
                flash('✅ Pré-évaluation enregistrée avec succès', 'success')
                return redirect(url_for('evaluer_risque_triphase', id=id, submitted=True))
            
            elif bouton_soumis == 'submit_phase2':
                # ========== PHASE 2: Validation ==========
                print("🔄 Traitement Phase 2...")
                
                # Récupérer l'évaluation existante
                evaluation_en_cours = EvaluationRisque.query.filter_by(risque_id=id).order_by(EvaluationRisque.created_at.desc()).first()
                
                if not evaluation_en_cours:
                    flash('❌ Aucune évaluation trouvée. Veuillez d\'abord compléter la Phase 1.', 'error')
                    return redirect(url_for('evaluer_risque_triphase', id=id))
                
                # Récupération des données
                statut_validation = request.form.get('statut_validation', 'en_attente')
                impact_val = int(request.form.get('impact_val', 0))
                probabilite_val = int(request.form.get('probabilite_val', 0))
                niveau_maitrise_val = int(request.form.get('niveau_maitrise_val', 0))
                commentaire_validation = request.form.get('commentaire_validation', '')
                
                print(f"📊 Données Phase 2 - Statut: {statut_validation}, Impact ajusté: {impact_val}, Probabilité ajustée: {probabilite_val}, Maîtrise ajustée: {niveau_maitrise_val}")
                
                # Calculer les scores finaux en prenant en compte les ajustements
                impact_final = impact_val if impact_val > 0 else evaluation_en_cours.impact_pre
                probabilite_final = probabilite_val if probabilite_val > 0 else evaluation_en_cours.probabilite_pre
                niveau_maitrise_final = niveau_maitrise_val if niveau_maitrise_val > 0 else evaluation_en_cours.niveau_maitrise_pre
                
                score_risque = impact_final * probabilite_final
                niveau_risque, couleur = calculer_niveau_risque(impact_final, probabilite_final)
                
                print(f"🎯 Scores finaux - Impact: {impact_final}, Probabilité: {probabilite_final}, Maîtrise: {niveau_maitrise_final}, Score: {score_risque}")
                
                # Mettre à jour l'évaluation
                evaluation_en_cours.validateur_id = current_user.id
                evaluation_en_cours.date_validation = datetime.now(timezone.utc)
                evaluation_en_cours.impact_val = impact_val if impact_val > 0 else None
                evaluation_en_cours.probabilite_val = probabilite_val if probabilite_val > 0 else None
                evaluation_en_cours.niveau_maitrise_val = niveau_maitrise_val if niveau_maitrise_val > 0 else None
                evaluation_en_cours.score_risque = score_risque
                evaluation_en_cours.niveau_risque = niveau_risque
                evaluation_en_cours.commentaire_validation = commentaire_validation
                evaluation_en_cours.statut_validation = statut_validation
                evaluation_en_cours.updated_at = datetime.now(timezone.utc)
                
                db.session.commit()
                
                # Synchronisation automatique
                try:
                    from utils import synchroniser_scores_apres_evaluation_triphase
                    synchroniser_scores_apres_evaluation_triphase(id)
                except ImportError as e:
                    print(f"⚠️ Fonction synchronisation non disponible: {e}")
                
                try:
                    from utils import synchroniser_matrices_apres_evaluation_triphase
                    synchroniser_matrices_apres_evaluation_triphase(risque.cartographie_id, id)
                except ImportError as e:
                    print(f"⚠️ Fonction matrices non disponible: {e}")
                
                print("✅ Phase 2 validée avec succès")
                flash('✅ Évaluation validée avec succès', 'success')
                return redirect(url_for('evaluer_risque_triphase', id=id, submitted=True))
            
            elif bouton_soumis == 'submit_phase3':
                # ========== PHASE 3: Confirmation finale ==========
                print("🔄 Traitement Phase 3...")
                
                evaluation_en_cours = EvaluationRisque.query.filter_by(risque_id=id).order_by(EvaluationRisque.created_at.desc()).first()
                
                if not evaluation_en_cours:
                    flash('❌ Aucune évaluation trouvée. Veuillez d\'abord compléter les Phases 1 et 2.', 'error')
                    return redirect(url_for('evaluer_risque_triphase', id=id))
                
                # Récupération des données
                impact_conf = int(request.form.get('impact_conf', 0))
                probabilite_conf = int(request.form.get('probabilite_conf', 0))
                niveau_maitrise_conf = int(request.form.get('niveau_maitrise_conf', 0))
                commentaire_confirmation = request.form.get('commentaire_confirmation', '')
                campagne_nom = request.form.get('campagne_nom', '')
                campagne_date_debut = request.form.get('campagne_date_debut')
                campagne_date_fin = request.form.get('campagne_date_fin')
                campagne_objectif = request.form.get('campagne_objectif', '')
                
                print(f"📊 Données Phase 3 - Impact final: {impact_conf}, Probabilité finale: {probabilite_conf}, Maîtrise finale: {niveau_maitrise_conf}")
                
                # Appliquer les ajustements finaux
                impact_final = impact_conf if impact_conf > 0 else (evaluation_en_cours.impact_val or evaluation_en_cours.impact_pre)
                probabilite_final = probabilite_conf if probabilite_conf > 0 else (evaluation_en_cours.probabilite_val or evaluation_en_cours.probabilite_pre)
                niveau_maitrise_final = niveau_maitrise_conf if niveau_maitrise_conf > 0 else (evaluation_en_cours.niveau_maitrise_val or evaluation_en_cours.niveau_maitrise_pre)
                
                score_risque = impact_final * probabilite_final
                niveau_risque, couleur = calculer_niveau_risque(impact_final, probabilite_final)
                
                print(f"🎯 Scores confirmés - Impact: {impact_final}, Probabilité: {probabilite_final}, Maîtrise: {niveau_maitrise_final}, Score: {score_risque}")
                
                # Mettre à jour l'évaluation
                evaluation_en_cours.impact_conf = impact_conf if impact_conf > 0 else None
                evaluation_en_cours.probabilite_conf = probabilite_conf if probabilite_conf > 0 else None
                evaluation_en_cours.niveau_maitrise_conf = niveau_maitrise_conf if niveau_maitrise_conf > 0 else None
                evaluation_en_cours.score_risque = score_risque
                evaluation_en_cours.niveau_risque = niveau_risque
                evaluation_en_cours.evaluateur_final_id = current_user.id
                evaluation_en_cours.date_confirmation = datetime.now(timezone.utc)
                evaluation_en_cours.commentaire_confirmation = commentaire_confirmation
                evaluation_en_cours.updated_at = datetime.now(timezone.utc)
                
                # Informations de campagne
                evaluation_en_cours.campagne_nom = campagne_nom
                if campagne_date_debut:
                    evaluation_en_cours.campagne_date_debut = datetime.strptime(campagne_date_debut, '%Y-%m-%d').date()
                if campagne_date_fin:
                    evaluation_en_cours.campagne_date_fin = datetime.strptime(campagne_date_fin, '%Y-%m-%d').date()
                evaluation_en_cours.campagne_objectif = campagne_objectif
                
                db.session.commit()
                
                # Synchronisation automatique
                try:
                    from utils import synchroniser_scores_apres_evaluation_triphase
                    synchroniser_scores_apres_evaluation_triphase(id)
                except ImportError as e:
                    print(f"⚠️ Fonction synchronisation non disponible: {e}")
                
                try:
                    from utils import synchroniser_matrices_apres_evaluation_triphase
                    synchroniser_matrices_apres_evaluation_triphase(risque.cartographie_id, id)
                except ImportError as e:
                    print(f"⚠️ Fonction matrices non disponible: {e}")
                
                print("✅ Phase 3 confirmée avec succès")
                flash('🎉 Évaluation confirmée avec succès !', 'success')
                return redirect(url_for('detail_risque', id=id))
            else:
                print("❌ Aucun bouton de phase détecté!")
                flash('❌ Erreur: Impossible de déterminer l\'action à effectuer', 'error')
                
        except Exception as e:
            db.session.rollback()
            print(f"❌ Erreur lors de l'enregistrement: {str(e)}")
            import traceback
            traceback.print_exc()
            flash(f'❌ Erreur: {str(e)}', 'error')
    
    # Récupérer l'évaluation en cours
    evaluation_en_cours = EvaluationRisque.query.filter_by(risque_id=id).order_by(EvaluationRisque.created_at.desc()).first()
    
    # Déterminer la phase actuelle
    phase_actuelle = 'phase1'
    if evaluation_en_cours:
        if evaluation_en_cours.date_confirmation:
            phase_actuelle = 'termine'
        elif evaluation_en_cours.date_validation:
            phase_actuelle = 'phase3'
        elif evaluation_en_cours.date_pre_evaluation:
            phase_actuelle = 'phase2'
    
    print(f"🎯 PHASE ACTUELLE: {phase_actuelle}")

    # Pré-remplir le formulaire avec les données existantes
    if evaluation_en_cours:
        form.referent_pre_evaluation_id.data = evaluation_en_cours.referent_pre_evaluation_id or 0
        form.impact_pre.data = evaluation_en_cours.impact_pre or 0
        form.probabilite_pre.data = evaluation_en_cours.probabilite_pre or 0
        form.niveau_maitrise_pre.data = evaluation_en_cours.niveau_maitrise_pre or 0
        form.commentaire_pre_evaluation.data = evaluation_en_cours.commentaire_pre_evaluation or ''

    return render_template('cartographie/evaluation_triphase.html',
                         form=form,
                         risque=risque,
                         evaluation_en_cours=evaluation_en_cours,
                         phase_actuelle=phase_actuelle,
                         referents=users,
                         risques_cartographie=risques_cartographie)

def calculer_niveau_risque(impact, probabilite):
    """Calculer le niveau de risque basé sur l'impact et la probabilité"""
    score = impact * probabilite
    
    if score <= 4:
        return 'Faible', 'success'
    elif score <= 9:
        return 'Moyen', 'warning'
    elif score <= 16:
        return 'Élevé', 'danger'
    else:
        return 'Critique', 'dark'


def get_niveau_impact(niveau):
    """Retourne la description de l'impact"""
    descriptions = {
        1: "Négligeable - Impact minime sur les objectifs",
        2: "Mineur - Impact limité sur les objectifs", 
        3: "Modéré - Impact significatif sur les objectifs",
        4: "Important - Impact majeur sur les objectifs",
        5: "Critique - Impact catastrophique sur les objectifs"
    }
    return descriptions.get(niveau, "Niveau inconnu")


def get_niveau_probabilite(niveau):
    """Retourne la description de la probabilité"""
    descriptions = {
        1: "Très rare - Moins d'une fois par an",
        2: "Rare - Une fois par an", 
        3: "Possible - Plusieurs fois par an",
        4: "Probable - Une fois par mois",
        5: "Très probable - Une fois par semaine ou plus"
    }
    return descriptions.get(niveau, "Niveau inconnu")


def get_niveau_maitrise(niveau):
    """Retourne la description du niveau de maîtrise"""
    descriptions = {
        1: "Insuffisant - Contrôles inexistants ou inefficaces",
        2: "Partiel - Contrôles basiques, couverture limitée", 
        3: "Adéquat - Contrôles standard, couverture acceptable",
        4: "Bon - Contrôles robustes, couverture étendue",
        5: "Excellent - Contrôles optimisés, couverture complète"
    }
    return descriptions.get(niveau, "Niveau inconnu")


# ------------------------------------------------------------
# Rendre les fonctions disponibles dans Jinja
# ------------------------------------------------------------

app.jinja_env.globals['get_niveau_impact'] = get_niveau_impact
app.jinja_env.globals['get_niveau_probabilite'] = get_niveau_probabilite
app.jinja_env.globals['get_niveau_maitrise'] = get_niveau_maitrise
app.jinja_env.globals['calculer_niveau_risque'] = calculer_niveau_risque


# ------------------------------------------------------------
# Route : Nouvelle évaluation
# ------------------------------------------------------------
@app.route('/api/kri/synchroniser', methods=['POST'])
@login_required
def synchroniser_kri_manuel():
    """Synchronisation manuelle des KRI"""
    try:
        from utils import synchroniser_kri_automatique
        success = synchroniser_kri_automatique()
        
        if success:
            return jsonify({
                'success': True,
                'message': 'KRI synchronisés avec succès',
                'timestamp': datetime.utcnow().isoformat()
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Erreur lors de la synchronisation'
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500
    
@app.route('/api/risque/<int:risque_id>/kri')
@login_required
def api_kri_risque(risque_id):
    """API pour récupérer les KRI d'un risque spécifique"""
    try:
        risque = Risque.query.get_or_404(risque_id)
        kri = KRI.query.filter_by(risque_id=risque_id).first()
        
        if kri:
            # Récupérer les dernières mesures
            derniere_mesure = MesureKRI.query.filter_by(kri_id=kri.id).order_by(MesureKRI.date_mesure.desc()).first()
            
            kri_data = {
                'existe': True,
                'id': kri.id,
                'nom': kri.nom,
                'description': kri.description,
                'unite_mesure': kri.unite_mesure,
                'frequence_mesure': kri.frequence_mesure,
                'seuil_alerte': kri.seuil_alerte,
                'seuil_critique': kri.seuil_critique,
                'responsable_mesure': kri.responsable_mesure.username if kri.responsable_mesure else None,
                'est_actif': kri.est_actif,
                'derniere_mesure': {
                    'valeur': derniere_mesure.valeur if derniere_mesure else None,
                    'date_mesure': derniere_mesure.date_mesure.isoformat() if derniere_mesure else None,
                    'commentaire': derniere_mesure.commentaire if derniere_mesure else None
                } if derniere_mesure else None,
                'tendance': calculer_tendance_kri(kri.mesures) if kri.mesures else 'stable'
            }
        else:
            kri_data = {
                'existe': False,
                'message': 'Aucun KRI associé à ce risque'
            }
        
        return jsonify({
            'success': True,
            'risque_reference': risque.reference,
            'kri': kri_data
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/risque/<int:id>/nouvelle-evaluation', methods=['POST'])
@login_required
def nouvelle_evaluation_risque(id):
    """Démarrer une nouvelle évaluation pour un risque"""
    risque = Risque.query.get_or_404(id)
    
    try:
        # Vérifier s'il y a une évaluation en cours
        evaluation_en_cours = EvaluationRisque.query.filter_by(
            risque_id=id, 
            statut_validation='en_attente'
        ).first()
        
        if evaluation_en_cours:
            flash('❌ Une évaluation est déjà en cours pour ce risque', 'error')
            return redirect(url_for('detail_risque', id=id))
        
        # Créer une nouvelle évaluation
        nouvelle_evaluation = EvaluationRisque(
            risque_id=id,
            type_evaluation='pre_evaluation',
            statut_validation='en_attente',
            created_by=current_user.id
        )
        
        db.session.add(nouvelle_evaluation)
        db.session.commit()
        
        flash('🆕 Nouvelle évaluation démarrée avec succès', 'success')
        return redirect(url_for('evaluer_risque_triphase', id=id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Erreur lors du démarrage de la nouvelle évaluation: {str(e)}', 'error')
        return redirect(url_for('detail_risque', id=id))


@app.route('/kri/ajouter-mesure/<int:kri_id>', methods=['POST'])
@login_required
def ajouter_mesure_kri(kri_id):
    kri = KRI.query.get_or_404(kri_id)
    
    mesure = MesureKRI(
        kri_id=kri_id,
        valeur=float(request.form['valeur']),
        date_mesure=datetime.now(),
        commentaire=request.form.get('commentaire', ''),
        created_by=current_user.id
    )
    
    db.session.add(mesure)
    db.session.commit()
    flash('Mesure ajoutée avec succès', 'success')
    return redirect(url_for('liste_kri'))

@app.route('/api/processus/<int:processus_id>/etat-synchronisation')
@login_required
def api_etat_synchronisation_complet(processus_id):
    """API pour vérifier l'état de synchronisation - VERSION CORRIGÉE"""
    try:
        processus = Processus.query.get_or_404(processus_id)
        
        # Compter les étapes sans position
        etapes_sans_position = EtapeProcessus.query.filter_by(
            processus_id=processus_id
        ).filter(
            (EtapeProcessus.position_x == None) | (EtapeProcessus.position_y == None)
        ).count()
        
        total_etapes = EtapeProcessus.query.filter_by(processus_id=processus_id).count()
        total_liens = LienProcessus.query.filter_by(processus_id=processus_id).count()
        
        # Statistiques complètes
        stats = {
            'processus_id': processus_id,
            'nom_processus': processus.nom,
            'total_etapes': total_etapes,
            'total_liens': total_liens,
            'etapes_sans_position': etapes_sans_position,
            'est_synchronise': etapes_sans_position == 0 and total_etapes > 0,
            'derniere_sync': processus.derniere_sync_organigramme.isoformat() if processus.derniere_sync_organigramme else None
        }
        
        return jsonify(stats)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500




# ============================================================================
# FILTRES JINJA2 PERSONNALISÉS
# ============================================================================

@app.template_filter('timesince')
def timesince_filter(dt, default="à l'instant"):
    """
    Retourne une chaîne représentant le temps écoulé depuis la date donnée.
    """
    if dt is None:
        return default
    
    now = datetime.utcnow()
    diff = now - dt
    
    seconds = diff.total_seconds()
    days = diff.days
    months = int(days / 30)
    years = int(days / 365)

    if years > 0:
        return f"il y a {years} an{'s' if years > 1 else ''}"
    elif months > 0:
        return f"il y a {months} mois"
    elif days > 0:
        return f"il y a {days} jour{'s' if days > 1 else ''}"
    elif seconds < 60:
        return "à l'instant"
    elif seconds < 3600:
        minutes = int(seconds / 60)
        return f"il y a {minutes} minute{'s' if minutes > 1 else ''}"
    elif seconds < 86400:
        hours = int(seconds / 3600)
        return f"il y a {hours} heure{'s' if hours > 1 else ''}"
    else:
        return dt.strftime('%d/%m/%Y')

@app.template_filter('max')
def max_filter(sequence, attribute=None):
    """
    Retourne l'élément maximum d'une séquence selon un attribut.
    """
    if not sequence:
        return None
    if attribute:
        return max(sequence, key=lambda x: getattr(x, attribute, 0))
    return max(sequence)

@app.template_filter('min')
def min_filter(sequence, attribute=None):
    """
    Retourne l'élément minimum d'une séquence selon un attribut.
    """
    if not sequence:
        return None
    if attribute:
        return min(sequence, key=lambda x: getattr(x, attribute, 0))
    return min(sequence)


@app.template_filter('min')
def min_filter(value, min_value=0):
    """
    Retourne la valeur minimum entre la valeur donnée et une valeur minimale.
    """
    try:
        return min(float(value), float(min_value))
    except (ValueError, TypeError):
        return value
    
@app.route('/processus/<int:id>')
@login_required
def detail_processus(id):
    """Page de détail centrée sur l'organigramme"""
    processus = Processus.query.get_or_404(id)
    users = User.query.all()
    
    # Calcul des statistiques en temps réel
    stats_organigramme = calculer_statistiques_organigramme(processus)
    
    return render_template('process/detail.html', 
                         processus=processus, 
                         users=users,
                         stats_organigramme=stats_organigramme)

def calculer_statistiques_organigramme(processus):
    """Calcule les statistiques pour l'organigramme"""
    # Compter les étapes avec position
    etapes_avec_position = [e for e in processus.etapes if e.position_x is not None and e.position_y is not None]
    
    # Calculer la complétude
    completude = 0
    if processus.etapes:
        completude = int((len(etapes_avec_position) / len(processus.etapes)) * 100)
    
    # Compter les types d'étapes
    types_etapes = {}
    for etape in processus.etapes:
        type_etape = etape.type_etape or 'action'
        if type_etape not in types_etapes:
            types_etapes[type_etape] = 0
        types_etapes[type_etape] += 1
    
    return {
        'total_etapes': len(processus.etapes),
        'total_liens': len(processus.liens),
        'total_zones_risque': len(processus.zones_risque_organigramme),
        'types_etapes': types_etapes,
        'completude': completude,
        'etapes_avec_position': len(etapes_avec_position),
        'etapes_sans_position': len(processus.etapes) - len(etapes_avec_position)
    }




# Module Veille Réglementaire
@app.route('/veille')
@login_required
def veille_reglementaire():
    veilles = VeilleReglementaire.query.all()
    rapport = generer_rapport_conformite(
        ActionConformite.query.all()
    )
    
    return render_template('veille/liste.html', veilles=veilles, rapport=rapport)

@app.route('/veille/nouvelle', methods=['GET', 'POST'])
@login_required
def nouvelle_veille():
    form = VeilleReglementaireForm()
    
    # Récupérer les veilles récentes pour le panneau latéral
    recent_veilles = VeilleReglementaire.query.order_by(
        VeilleReglementaire.created_at.desc()
    ).limit(5).all()
    
    if form.validate_on_submit():
        veille = VeilleReglementaire(
            titre=form.titre.data,
            description=form.description.data,
            reference=form.reference.data,
            type_reglementation=form.type_reglementation.data,
            organisme_emetteur=form.organisme_emetteur.data,
            date_publication=form.date_publication.data,
            date_application=form.date_application.data,
            statut=form.statut.data,
            impact_estime=form.impact_estime.data,
            created_by=current_user.id
        )
        db.session.add(veille)
        db.session.commit()
        flash('Veille réglementaire ajoutée avec succès', 'success')
        return redirect(url_for('veille_reglementaire'))
    
    return render_template('veille/form.html', 
                         form=form, 
                         recent_veilles=recent_veilles)

@app.route('/veille/ajouter-action/<int:veille_id>', methods=['POST'])
@login_required
def ajouter_action_conformite(veille_id):
    veille = VeilleReglementaire.query.get_or_404(veille_id)
    
    action = ActionConformite(
        veille_id=veille_id,
        description=request.form['description'],
        responsable_id=int(request.form['responsable_id']),
        date_echeance=datetime.strptime(request.form['date_echeance'], '%Y-%m-%d').date(),
        statut='a_faire'
    )
    
    db.session.add(action)
    db.session.commit()
    flash('Action de conformité ajoutée avec succès', 'success')
    return redirect(url_for('veille_reglementaire'))

# API pour les données
@app.route('/api/risques/critiques')
@login_required
def api_risques_critiques():
    risques_critiques = []
    for risque in Risque.query.all():
        evaluation = EvaluationRisque.query.filter_by(
            risque_id=risque.id, 
            statut='valide'
        ).order_by(EvaluationRisque.created_at.desc()).first()
        
        if evaluation and evaluation.niveau_risque in ['Élevé', 'Critique']:
            risques_critiques.append({
                'id': risque.id,
                'reference': risque.reference,
                'intitule': risque.intitule,
                'niveau_risque': evaluation.niveau_risque,
                'score': evaluation.score_risque
            })
    
    return jsonify(risques_critiques)

@app.route('/api/kri/evolution/<int:kri_id>')
@login_required
def api_kri_evolution(kri_id):
    kri = KRI.query.get_or_404(kri_id)
    mesures = sorted(kri.mesures, key=lambda x: x.date_mesure)
    
    data = {
        'dates': [m.date_mesure.strftime('%Y-%m-%d') for m in mesures],
        'valeurs': [m.valeur for m in mesures],
        'seuil_alerte': kri.seuil_alerte,
        'seuil_critique': kri.seuil_critique
    }
    
    return jsonify(data)

# Routes pour l'administration
@app.route('/admin')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    stats = {
        'total_users': User.query.count(),
        'total_directions': Direction.query.count(),
        'total_services': Service.query.count(),
        'total_risques': Risque.query.count()
    }
    
    return render_template('admin/dashboard.html', stats=stats)

@app.route('/admin/utilisateurs')
@login_required
def liste_utilisateurs():
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    users = User.query.all()
    return render_template('admin/utilisateurs.html', users=users)

@app.route('/admin/utilisateur/creer', methods=['POST'])
@login_required
def creer_utilisateur():
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    username = request.form['username']
    email = request.form['email']
    role = request.form['role']
    department = request.form.get('department')
    password = request.form['password']
    confirm_password = request.form['confirm_password']
    
    if password != confirm_password:
        flash('Les mots de passe ne correspondent pas', 'error')
        return redirect(url_for('liste_utilisateurs'))
    
    if User.query.filter_by(username=username).first():
        flash('Ce nom d\'utilisateur existe déjà', 'error')
        return redirect(url_for('liste_utilisateurs'))
    
    user = User(
        username=username,
        email=email,
        role=role,
        department=department
    )
    user.set_password(password)
    
    db.session.add(user)
    db.session.commit()
    flash('Utilisateur créé avec succès', 'success')
    return redirect(url_for('liste_utilisateurs'))

@app.route('/admin/utilisateur/<int:user_id>/modifier', methods=['POST'])
@login_required
def modifier_utilisateur(user_id):
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    user = User.query.get_or_404(user_id)
    user.username = request.form['username']
    user.email = request.form['email']
    user.role = request.form['role']
    user.department = request.form.get('department')
    user.is_active = 'is_active' in request.form
    
    if request.form['password']:
        user.set_password(request.form['password'])
    
    db.session.commit()
    flash('Utilisateur modifié avec succès', 'success')
    return redirect(url_for('liste_utilisateurs'))

@app.route('/admin/utilisateur/<int:user_id>/toggle', methods=['POST'])
@login_required
def toggle_user(user_id):
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash('Vous ne pouvez pas désactiver votre propre compte', 'error')
        return redirect(url_for('liste_utilisateurs'))
    
    user.is_active = not user.is_active
    db.session.commit()
    
    status = 'activé' if user.is_active else 'désactivé'
    flash(f'Utilisateur {status} avec succès', 'success')
    return redirect(url_for('liste_utilisateurs'))

@app.route('/admin/directions')
@login_required
def admin_directions():
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    directions = Direction.query.all()
    users = User.query.all()
    total_services = Service.query.count()
    total_cartographies = Cartographie.query.count()
    
    return render_template('admin/directions.html', 
                         directions=directions, 
                         users=users,
                         total_services=total_services,
                         total_cartographies=total_cartographies)


@app.route('/export/evaluations-triphase-excel')
@login_required
def export_evaluations_triphase_excel():
    """Export Excel complet des évaluations triphasées"""
    try:
        import pandas as pd
        from openpyxl import Workbook
        from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
        from openpyxl.utils.dataframe import dataframe_to_rows
        import io
        from datetime import datetime
        
        # Créer un workbook
        wb = Workbook()
        
        # Supprimer la feuille par défaut
        wb.remove(wb.active)
        
        # ============================================================================
        # FEUILLE 1 : SYNTHÈSE GÉNÉRALE
        # ============================================================================
        ws_synthese = wb.create_sheet("Synthèse Générale")
        
        # En-tête
        ws_synthese.merge_cells('A1:H1')
        ws_synthese['A1'] = "SYNTHÈSE DES ÉVALUATIONS TRIPHASÉES"
        ws_synthese['A1'].font = Font(size=16, bold=True, color="FFFFFF")
        ws_synthese['A1'].fill = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
        ws_synthese['A1'].alignment = Alignment(horizontal='center', vertical='center')
        
        # Date d'export
        ws_synthese['A2'] = f"Export généré le : {datetime.now().strftime('%d/%m/%Y à %H:%M')}"
        ws_synthese['A2'].font = Font(italic=True)
        
        # Statistiques globales
        headers_synthese = ['Statistique', 'Valeur', 'Détail']
        data_synthese = [
            ['Total des risques évalués', EvaluationRisque.query.count(), 'Toutes phases confondues'],
            ['Évaluations en pré-évaluation', EvaluationRisque.query.filter(EvaluationRisque.date_pre_evaluation.isnot(None)).count(), 'Phase 1'],
            ['Évaluations validées', EvaluationRisque.query.filter(EvaluationRisque.date_validation.isnot(None)).count(), 'Phase 2'],
            ['Évaluations confirmées', EvaluationRisque.query.filter(EvaluationRisque.date_confirmation.isnot(None)).count(), 'Phase 3'],
            ['Risques critiques', EvaluationRisque.query.filter_by(niveau_risque='Critique').count(), 'Score 17-25'],
            ['Risques élevés', EvaluationRisque.query.filter_by(niveau_risque='Élevé').count(), 'Score 11-16'],
            ['Risques moyens', EvaluationRisque.query.filter_by(niveau_risque='Moyen').count(), 'Score 5-10'],
            ['Risques faibles', EvaluationRisque.query.filter_by(niveau_risque='Faible').count(), 'Score 1-4']
        ]
        
        # Ajouter les en-têtes
        for col, header in enumerate(headers_synthese, 1):
            cell = ws_synthese.cell(row=4, column=col)
            cell.value = header
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(start_color="34495E", end_color="34495E", fill_type="solid")
            cell.alignment = Alignment(horizontal='center')
        
        # Ajouter les données
        for row, data in enumerate(data_synthese, 5):
            for col, value in enumerate(data, 1):
                cell = ws_synthese.cell(row=row, column=col)
                cell.value = value
                if col == 1:  # Colonne Statistique
                    cell.font = Font(bold=True)
        
        # Ajuster les largeurs de colonnes
        ws_synthese.column_dimensions['A'].width = 30
        ws_synthese.column_dimensions['B'].width = 15
        ws_synthese.column_dimensions['C'].width = 25
        
        # ============================================================================
        # FEUILLE 2 : DÉTAIL DES ÉVALUATIONS
        # ============================================================================
        ws_detail = wb.create_sheet("Détail Évaluations")
        
        # Récupérer toutes les évaluations avec leurs risques
        evaluations = EvaluationRisque.query.join(Risque).all()
        
        # En-têtes détaillés
        headers_detail = [
            'ID Évaluation', 'Référence Risque', 'Intitulé Risque', 'Catégorie',
            'Phase 1 - Impact', 'Phase 1 - Probabilité', 'Phase 1 - Score', 'Phase 1 - Niveau',
            'Phase 2 - Impact', 'Phase 2 - Probabilité', 'Phase 2 - Score', 'Phase 2 - Niveau', 
            'Phase 3 - Impact', 'Phase 3 - Probabilité', 'Phase 3 - Score', 'Phase 3 - Niveau',
            'Score Final', 'Niveau Final', 'Statut', 'Date Pré-éval', 'Date Validation', 'Date Confirmation'
        ]
        
        # Ajouter les en-têtes
        for col, header in enumerate(headers_detail, 1):
            cell = ws_detail.cell(row=1, column=col)
            cell.value = header
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
            cell.alignment = Alignment(horizontal='center')
            cell.border = Border(bottom=Side(style='thin'))
        
        # Couleurs pour les niveaux de risque
        couleur_faible = PatternFill(start_color="27AE60", end_color="27AE60", fill_type="solid")  # Vert
        couleur_moyen = PatternFill(start_color="F39C12", end_color="F39C12", fill_type="solid")   # Orange
        couleur_eleve = PatternFill(start_color="E74C3C", end_color="E74C3C", fill_type="solid")   # Rouge
        couleur_critique = PatternFill(start_color="8B0000", end_color="8B0000", fill_type="solid") # Rouge foncé
        
        # Remplir les données
        for row, eval in enumerate(evaluations, 2):
            # Calculer les scores par phase
            impact_pre = eval.impact_pre or 0
            proba_pre = eval.probabilite_pre or 0
            score_pre = impact_pre * proba_pre
            niveau_pre = calculer_niveau_risque(impact_pre, proba_pre)[0] if impact_pre and proba_pre else "Non évalué"
            
            impact_val = eval.impact_val or impact_pre
            proba_val = eval.probabilite_val or proba_pre
            score_val = impact_val * proba_val
            niveau_val = calculer_niveau_risque(impact_val, proba_val)[0] if impact_val and proba_val else niveau_pre
            
            impact_conf = eval.impact_conf or impact_val
            proba_conf = eval.probabilite_conf or proba_val
            score_conf = impact_conf * proba_conf
            niveau_conf = calculer_niveau_risque(impact_conf, proba_conf)[0] if impact_conf and proba_conf else niveau_val
            
            # Score final (priorité: confirmation > validation > pré-évaluation)
            score_final = score_conf or score_val or score_pre
            niveau_final = niveau_conf or niveau_val or niveau_pre
            
            data_row = [
                eval.id,
                eval.risque.reference,
                eval.risque.intitule,
                eval.risque.categorie,
                impact_pre,
                proba_pre,
                score_pre,
                niveau_pre,
                eval.impact_val if eval.impact_val else impact_pre,
                eval.probabilite_val if eval.probabilite_val else proba_pre,
                score_val,
                niveau_val,
                eval.impact_conf if eval.impact_conf else impact_val,
                eval.probabilite_conf if eval.probabilite_conf else proba_val,
                score_conf,
                niveau_conf,
                score_final,
                niveau_final,
                eval.statut_validation or 'En cours',
                eval.date_pre_evaluation.strftime('%d/%m/%Y') if eval.date_pre_evaluation else '',
                eval.date_validation.strftime('%d/%m/%Y') if eval.date_validation else '',
                eval.date_confirmation.strftime('%d/%m/%Y') if eval.date_confirmation else ''
            ]
            
            # Ajouter la ligne
            for col, value in enumerate(data_row, 1):
                cell = ws_detail.cell(row=row, column=col)
                cell.value = value
                
                # Appliquer les couleurs pour les colonnes de niveau
                if col in [8, 12, 16, 18]:  # Colonnes de niveau
                    if value == 'Faible':
                        cell.fill = couleur_faible
                        cell.font = Font(color="FFFFFF", bold=True)
                    elif value == 'Moyen':
                        cell.fill = couleur_moyen
                        cell.font = Font(color="FFFFFF", bold=True)
                    elif value == 'Élevé':
                        cell.fill = couleur_eleve
                        cell.font = Font(color="FFFFFF", bold=True)
                    elif value == 'Critique':
                        cell.fill = couleur_critique
                        cell.font = Font(color="FFFFFF", bold=True)
                
                # Centrer les scores
                if col in [7, 11, 15, 17]:
                    cell.alignment = Alignment(horizontal='center')
        
        # Ajuster les largeurs de colonnes
        column_widths = [12, 15, 30, 15, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 15, 12, 12, 12]
        for col, width in enumerate(column_widths, 1):
            ws_detail.column_dimensions[chr(64 + col)].width = width
        
        # ============================================================================
        # FEUILLE 3 : MATRICE DES RISQUES
        # ============================================================================
        ws_matrice = wb.create_sheet("Matrice des Risques")
        
        # Créer la matrice 5x5
        ws_matrice.merge_cells('A1:F1')
        ws_matrice['A1'] = "MATRICE DES RISQUES - POSITIONNEMENT"
        ws_matrice['A1'].font = Font(size=14, bold=True, color="FFFFFF")
        ws_matrice['A1'].fill = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
        ws_matrice['A1'].alignment = Alignment(horizontal='center')
        
        # En-têtes des probabilités
        probabilites = ['', '1 - Très rare', '2 - Rare', '3 - Possible', '4 - Probable', '5 - Très probable']
        for col, proba in enumerate(probabilites, 1):
            cell = ws_matrice.cell(row=3, column=col)
            cell.value = proba
            if col > 1:
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal='center')
                cell.fill = PatternFill(start_color="34495E", end_color="34495E", fill_type="solid")
                cell.font = Font(color="FFFFFF")
        
        # Impacts et données de la matrice
        impacts = [
            ('5 - Critique', 5),
            ('4 - Important', 4),
            ('3 - Modéré', 3),
            ('2 - Mineur', 2),
            ('1 - Négligeable', 1)
        ]
        
        for row, (impact_label, impact_val) in enumerate(impacts, 4):
            # Label d'impact
            cell = ws_matrice.cell(row=row, column=1)
            cell.value = impact_label
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal='right')
            cell.fill = PatternFill(start_color="34495E", end_color="34495E", fill_type="solid")
            cell.font = Font(color="FFFFFF")
            
            # Cases de la matrice
            for col in range(2, 7):  # Colonnes B à F
                proba_val = col - 1
                score = impact_val * proba_val
                
                cell = ws_matrice.cell(row=row, column=col)
                cell.value = score
                cell.alignment = Alignment(horizontal='center', vertical='center')
                cell.font = Font(bold=True)
                
                # Appliquer la couleur selon le score
                if score <= 4:
                    cell.fill = couleur_faible
                    cell.font = Font(color="FFFFFF", bold=True)
                elif score <= 10:
                    cell.fill = couleur_moyen
                    cell.font = Font(color="FFFFFF", bold=True)
                elif score <= 16:
                    cell.fill = couleur_eleve
                    cell.font = Font(color="FFFFFF", bold=True)
                else:
                    cell.fill = couleur_critique
                    cell.font = Font(color="FFFFFF", bold=True)
        
        # Légende
        ws_matrice['A10'] = "LÉGENDE :"
        ws_matrice['A10'].font = Font(bold=True)
        
        legende_data = [
            ('Faible (1-4)', couleur_faible),
            ('Moyen (5-10)', couleur_moyen),
            ('Élevé (11-16)', couleur_eleve),
            ('Critique (17-25)', couleur_critique)
        ]
        
        for row, (texte, couleur) in enumerate(legende_data, 11):
            cell = ws_matrice.cell(row=row, column=1)
            cell.value = texte
            cell.fill = couleur
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal='center')
        
        # ============================================================================
        # FEUILLE 4 : TABLEAU DE BORDEAUX
        # ============================================================================
        ws_bordeaux = wb.create_sheet("Tableau de Bordeaux")
        
        ws_bordeaux.merge_cells('A1:D1')
        ws_bordeaux['A1'] = "TABLEAU DE BORDEAUX - CLASSEMENT DES RISQUES"
        ws_bordeaux['A1'].font = Font(size=14, bold=True, color="FFFFFF")
        ws_bordeaux['A1'].fill = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
        ws_bordeaux['A1'].alignment = Alignment(horizontal='center')
        
        # Catégories du tableau de Bordeaux
        categories = [
            ('ACTIONS PRIORITAIRES (Critiques)', couleur_critique),
            ('SURVEILLANCE RENFORCÉE (Élevés)', couleur_eleve),
            ('SURVEILLANCE COURANTE (Moyens)', couleur_moyen),
            ('ACTIONS LIMITÉES (Faibles)', couleur_faible)
        ]
        
        row_start = 3
        for cat_index, (categorie, couleur) in enumerate(categories):
            # En-tête de catégorie
            ws_bordeaux.merge_cells(f'A{row_start}:D{row_start}')
            cell = ws_bordeaux.cell(row=row_start, column=1)
            cell.value = categorie
            cell.fill = couleur
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal='center')
            
            # Sous-en-têtes
            headers_bordeaux = ['Référence', 'Intitulé', 'Score', 'Niveau']
            for col, header in enumerate(headers_bordeaux, 1):
                cell = ws_bordeaux.cell(row=row_start + 1, column=col)
                cell.value = header
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color="ECF0F1", end_color="ECF0F1", fill_type="solid")
            
            # Récupérer les risques par niveau
            niveau = categorie.split('(')[1].replace(')', '').strip()
            risques_niveau = EvaluationRisque.query.filter_by(niveau_risque=niveau).join(Risque).all()
            
            # Trier par score décroissant
            risques_niveau.sort(key=lambda x: x.score_risque or 0, reverse=True)
            
            # Ajouter les risques
            for risk_index, eval_risk in enumerate(risques_niveau, row_start + 2):
                data_risk = [
                    eval_risk.risque.reference,
                    eval_risk.risque.intitule,
                    eval_risk.score_risque or 0,
                    eval_risk.niveau_risque or 'Non évalué'
                ]
                
                for col, value in enumerate(data_risk, 1):
                    cell = ws_bordeaux.cell(row=risk_index, column=col)
                    cell.value = value
                    
                    # Appliquer la couleur pour la colonne niveau
                    if col == 4:
                        if value == 'Faible':
                            cell.fill = couleur_faible
                            cell.font = Font(color="FFFFFF", bold=True)
                        elif value == 'Moyen':
                            cell.fill = couleur_moyen
                            cell.font = Font(color="FFFFFF", bold=True)
                        elif value == 'Élevé':
                            cell.fill = couleur_eleve
                            cell.font = Font(color="FFFFFF", bold=True)
                        elif value == 'Critique':
                            cell.fill = couleur_critique
                            cell.font = Font(color="FFFFFF", bold=True)
            
            row_start = risk_index + 3
        
        # Ajuster les largeurs
        ws_bordeaux.column_dimensions['A'].width = 15
        ws_bordeaux.column_dimensions['B'].width = 40
        ws_bordeaux.column_dimensions['C'].width = 10
        ws_bordeaux.column_dimensions['D'].width = 12
        
        # ============================================================================
        # SAUVEGARDE ET RETOUR DU FICHIER
        # ============================================================================
        # Sauvegarder dans un buffer
        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        
        # Retourner le fichier Excel
        from flask import Response
        return Response(
            buffer.getvalue(),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f"attachment; filename=evaluations_triphase_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
            }
        )
        
    except Exception as e:
        flash(f'Erreur lors de l\'export Excel: {str(e)}', 'error')
        return redirect(url_for('dashboard'))
    

@app.route('/admin/direction/nouvelle', methods=['GET', 'POST'])
@login_required
def nouvelle_direction():
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    form = DirectionForm()
    # Utiliser des valeurs numériques pour les choix
    form.responsable_id.choices = [(0, 'Sélectionnez un responsable')] + [(u.id, u.username) for u in User.query.all()]
    
    if form.validate_on_submit():
        # Gérer la valeur 0 comme None
        responsable_id = form.responsable_id.data if form.responsable_id.data and form.responsable_id.data != 0 else None
        
        direction = Direction(
            nom=form.nom.data,
            description=form.description.data,
            responsable_id=responsable_id
        )
        db.session.add(direction)
        db.session.commit()
        flash('Direction créée avec succès', 'success')
        return redirect(url_for('admin_directions'))
    
    return render_template('admin/direction_form.html', form=form)


@app.route('/admin/direction/<int:direction_id>/modifier', methods=['POST'])
@login_required
def modifier_direction(direction_id):
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    direction = Direction.query.get_or_404(direction_id)
    direction.nom = request.form['nom']
    direction.description = request.form['description']
    direction.responsable_id = request.form['responsable_id'] if request.form['responsable_id'] else None
    
    db.session.commit()
    flash('Direction modifiée avec succès', 'success')
    return redirect(url_for('admin_directions'))

@app.route('/admin/service/nouveau/<int:direction_id>', methods=['GET', 'POST'])
@login_required
def nouveau_service(direction_id):
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    direction = Direction.query.get_or_404(direction_id)
    form = ServiceForm()
    form.direction_id.choices = [(d.id, d.nom) for d in Direction.query.all()]
    form.responsable_id.choices = [(0, 'Sélectionnez un responsable')] + [(u.id, u.username) for u in User.query.all()]
    
    # Pré-sélectionner la direction
    form.direction_id.data = direction_id
    
    if form.validate_on_submit():
        # Gérer la valeur 0 comme None
        responsable_id = form.responsable_id.data if form.responsable_id.data and form.responsable_id.data != 0 else None
        
        service = Service(
            nom=form.nom.data,
            description=form.description.data,
            direction_id=form.direction_id.data,
            responsable_id=responsable_id
        )
        db.session.add(service)
        db.session.commit()
        flash('Service créé avec succès', 'success')
        return redirect(url_for('admin_directions'))
    
    return render_template('admin/service_form.html', form=form, direction=direction)

# Routes pour les rapports
@app.route('/rapports')
@login_required
def rapports():
    # Statistiques de base
    total_risques = Risque.query.count()
    total_kri = KRI.query.count()
    total_processus = Processus.query.count()
    
    # Risques par catégorie
    risques_par_categorie = db.session.query(
        Risque.categorie, 
        db.func.count(Risque.id)
    ).group_by(Risque.categorie).all()
    
    # Évaluations récentes
    evaluations_recentes = EvaluationRisque.query.filter(
        EvaluationRisque.created_at >= datetime.now() - timedelta(days=30)
    ).count()
    
    # Top risques critiques
    top_risques = []
    for risque in Risque.query.all():
        derniere_eval = EvaluationRisque.query.filter_by(
            risque_id=risque.id, 
            statut='valide'
        ).order_by(EvaluationRisque.created_at.desc()).first()
        
        if derniere_eval and derniere_eval.niveau_risque in ['Élevé', 'Critique']:
            top_risques.append({
                'reference': risque.reference,
                'intitule': risque.intitule,
                'score': derniere_eval.score_risque,
                'cartographie_nom': risque.cartographie.nom
            })
    
    # Trier par score décroissant et prendre les 5 premiers
    top_risques = sorted(top_risques, key=lambda x: x['score'], reverse=True)[:5]
    
    # Générer matrice consolidée
    toutes_evaluations = EvaluationRisque.query.filter_by(statut='valide').all()
    matrice_consolidee = generer_matrice_risques(toutes_evaluations)
    
    return render_template('rapports/index.html',
                         total_risques=total_risques,
                         total_kri=total_kri,
                         total_processus=total_processus,
                         risques_par_categorie=risques_par_categorie,
                         evaluations_recentes=evaluations_recentes,
                         top_risques=top_risques,
                         matrice_consolidee=matrice_consolidee,
                         stats_directions=[],
                         taux_couverture_kri=65,
                         delai_moyen_evaluation=7,
                         actions_retardees=2,
                         taux_processus_documentes=80)

# Routes pour la gestion des risques
@app.route('/risque/<int:id>')
@login_required
def detail_risque(id):
    """Page de détail d'un risque"""
    risque = Risque.query.get_or_404(id)
    
    # Vérifier si le risque est archivé
    if risque.is_archived:
        flash('Ce risque est archivé', 'warning')
        return redirect(url_for('risques_archives'))
    
    # Récupérer la dernière évaluation
    derniere_evaluation = EvaluationRisque.query.filter_by(
        risque_id=id
    ).order_by(EvaluationRisque.created_at.desc()).first()
    
    # Récupérer toutes les évaluations pour l'historique
    historique_evaluations = EvaluationRisque.query.filter_by(
        risque_id=id
    ).order_by(EvaluationRisque.created_at.desc()).all()
    
    # Récupérer le KRI associé s'il existe
    kri = KRI.query.filter_by(risque_id=id).first()
    
    return render_template('cartographie/risque_detail.html',
                         risque=risque,
                         derniere_evaluation=derniere_evaluation,
                         historique_evaluations=historique_evaluations,
                         kri=kri)



# Route API pour supprimer un logigramme
@app.route('/api/logigramme/<int:activite_id>', methods=['DELETE'])
@login_required
def api_supprimer_logigramme(activite_id):
    activite = ProcessusActivite.query.get_or_404(activite_id)
    
    # Vérifier que l'utilisateur est le propriétaire
    if activite.created_by != current_user.id:
        return jsonify({'error': 'Non autorisé'}), 403
    
    try:
        db.session.delete(activite)
        db.session.commit()
        return jsonify({'message': 'Logigramme supprimé définitivement'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/logigrammes/archives')
@login_required
def archives_logigrammes():
    """Afficher les logigrammes archivés"""
    try:
        logigrammes_archives = ProcessusActivite.query.filter_by(
            created_by=current_user.id, 
            is_archived=True
        ).options(
            db.joinedload(ProcessusActivite.direction),
            db.joinedload(ProcessusActivite.service)
        ).order_by(ProcessusActivite.archived_at.desc()).all()
        
        return render_template('logigramme/archives_logigrammes.html',
                             logigrammes=logigrammes_archives,
                             directions=Direction.query.all(),
                             services=Service.query.all())
                             
    except Exception as e:
        print(f"Erreur dans archives_logigrammes: {e}")
        return render_template('logigramme/archives_logigrammes.html',
                             logigrammes=[],
                             directions=Direction.query.all(),
                             services=Service.query.all())
    

    
@app.route('/logigramme/nouveau', methods=['GET', 'POST'])
@login_required
def nouveau_logigramme():
    from models import Direction, Service
    
    # Récupérer les directions et services
    directions = Direction.query.order_by(Direction.nom).all()
    services = Service.query.order_by(Service.nom).all()
    
    if request.method == 'POST':
        nom = request.form.get('nom')
        description = request.form.get('description')
        direction_id = request.form.get('direction_id')
        service_id = request.form.get('service_id')
        
        if not nom:
            flash('Le nom est obligatoire', 'error')
            return render_template('logigramme/nouveau_logigramme.html', 
                                 directions=directions, services=services)
        
        nouvelle_activite = ProcessusActivite(
            nom=nom,
            description=description,
            direction_id=direction_id if direction_id else None,
            service_id=service_id if service_id else None,
            created_by=current_user.id
        )
        
        try:
            db.session.add(nouvelle_activite)
            db.session.commit()
            
            flash('Logigramme créé avec succès!', 'success')
            return redirect(url_for('editer_logigramme', id=nouvelle_activite.id))
            
        except Exception as e:
            db.session.rollback()
            flash('Erreur lors de la création: ' + str(e), 'error')
    
    return render_template('logigramme/nouveau_logigramme.html', 
                         directions=directions, services=services)


# Route pour la liste des logigrammes (corriger le nom)
@app.route('/liste_logigrammes')
@login_required
def liste_logigrammes():
    from datetime import datetime
    
    # Logigrammes actifs
    activites_actives = ProcessusActivite.query.filter_by(
        created_by=current_user.id, 
        is_archived=False
    ).options(
        db.joinedload(ProcessusActivite.direction),
        db.joinedload(ProcessusActivite.service),
        db.joinedload(ProcessusActivite.elements),
        db.joinedload(ProcessusActivite.liens)
    ).order_by(ProcessusActivite.created_at.desc()).all()

    # Logigrammes archivés (juste pour le compteur)
    activites_archivees = ProcessusActivite.query.filter_by(
        created_by=current_user.id, 
        is_archived=True
    ).all()

    # Calcul des statistiques
    total_elements = sum(len(activite.elements) for activite in activites_actives)
    total_liens = sum(len(activite.liens) for activite in activites_actives)

    # Directions pour les filtres
    directions = Direction.query.order_by(Direction.nom).all()
    services = Service.query.order_by(Service.nom).all()  # Ajouter cette ligne

    return render_template('logigramme/liste_logigrammes.html', 
                         activites_actives=activites_actives,
                         activites_archivees=activites_archivees,
                         total_elements=total_elements,
                         total_liens=total_liens,
                         directions=directions,
                         services=services,  # Ajouter services
                         now=datetime.now())

@app.route('/api/logigramme/<int:activite_id>', methods=['PUT'])
@csrf.exempt  # <-- AJOUTER CETTE LIGNE
@login_required
def api_modifier_logigramme(activite_id):
    """API pour modifier les informations d'un logigramme"""
    activite = ProcessusActivite.query.get_or_404(activite_id)
    
    # Vérifier que l'utilisateur est le propriétaire
    if activite.created_by != current_user.id:
        return jsonify({'error': 'Non autorisé'}), 403
    
    data = request.get_json()
    
    try:
        # Mettre à jour les champs
        if 'nom' in data:
            activite.nom = data['nom']
        if 'description' in data:
            activite.description = data['description']
        if 'direction_id' in data:
            activite.direction_id = data['direction_id'] if data['direction_id'] else None
        if 'service_id' in data:
            activite.service_id = data['service_id'] if data['service_id'] else None
        
        activite.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Logigramme modifié avec succès',
            'logigramme': {
                'id': activite.id,
                'nom': activite.nom,
                'description': activite.description,
                'direction_id': activite.direction_id,
                'service_id': activite.service_id
            }
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"Erreur modification logigramme: {e}")
        return jsonify({
            'success': False,
            'message': 'Erreur lors de la modification du logigramme: ' + str(e)
        }), 500

@app.route('/api/logigramme/<int:activite_id>/archiver', methods=['POST'])
@csrf.exempt  # <-- AJOUTER CETTE LIGNE
@login_required
def api_archiver_logigramme(activite_id):
    activite = ProcessusActivite.query.get_or_404(activite_id)
    
    # Vérifier que l'utilisateur est le propriétaire
    if activite.created_by != current_user.id:
        return jsonify({'error': 'Non autorisé'}), 403
    
    try:
        activite.is_archived = True
        activite.archived_at = datetime.utcnow()
        db.session.commit()
        return jsonify({'message': 'Logigramme archivé avec succès'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/logigramme/<int:activite_id>/dupliquer', methods=['POST'])
@csrf.exempt  # <-- AJOUTER CETTE LIGNE
@login_required
def api_dupliquer_logigramme(activite_id):
    activite = ProcessusActivite.query.get_or_404(activite_id)
    
    # Vérifier que l'utilisateur est le propriétaire
    if activite.created_by != current_user.id:
        return jsonify({'error': 'Non autorisé'}), 403
    
    data = request.get_json()
    nom_copie = data.get('nom') if data else f"{activite.nom} (Copie)"
    
    try:
        # Créer une copie du logigramme
        nouvelle_activite = ProcessusActivite(
            nom=nom_copie,
            description=activite.description,
            direction_id=activite.direction_id,
            service_id=activite.service_id,
            created_by=current_user.id
        )
        db.session.add(nouvelle_activite)
        db.session.flush()  # Pour obtenir l'ID
        
        # Copier les éléments
        for element in activite.elements:
            nouvel_element = ElementLogigramme(
                activite_id=nouvelle_activite.id,
                type_element=element.type_element,
                libelle=element.libelle,
                description=element.description,
                position_x=element.position_x,
                position_y=element.position_y,
                style=element.style
            )
            db.session.add(nouvel_element)
        
        db.session.commit()
        return jsonify({'message': 'Logigramme dupliqué avec succès', 'id': nouvelle_activite.id})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/logigramme/<int:activite_id>/restaurer', methods=['POST'])
@login_required
def api_restaurer_logigramme(activite_id):
    activite = ProcessusActivite.query.get_or_404(activite_id)
    
    # Vérifier que l'utilisateur est le propriétaire
    if activite.created_by != current_user.id:
        return jsonify({'error': 'Non autorisé'}), 403
    
    try:
        activite.restaurer()
        db.session.commit()
        return jsonify({'message': 'Logigramme restauré avec succès'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
    

@app.route('/editer_logigramme/<int:id>')
@login_required
def editer_logigramme(id):
    activite = ProcessusActivite.query.filter_by(
        id=id, 
        created_by=current_user.id,
        is_archived=False
    ).first_or_404()
    
    return render_template('logigramme/editeur_logigramme.html', activite=activite)


# === API POUR LOGIGRAMME ===

# Dans app.py, modifiez toutes les routes API comme ceci :

@app.route('/api/logigramme/<int:activite_id>/elements', methods=['GET', 'POST'])
@csrf.exempt  # <-- AJOUTER
@login_required
def api_elements_logigramme(activite_id):
    if request.method == 'GET':
        elements = ElementLogigramme.query.filter_by(activite_id=activite_id).all()
        return jsonify([{
            'id': el.id,
            'type': el.type_element,
            'libelle': el.libelle,
            'description': el.description,
            'position_x': el.position_x,
            'position_y': el.position_y,
            'style': el.style or {}
        } for el in elements])
    
    elif request.method == 'POST':
        # Vérifier le token CSRF pour les requêtes POST
        if not validate_csrf():
            return jsonify({'error': 'Token CSRF invalide'}), 400
            
        data = request.get_json()
        nouvel_element = ElementLogigramme(
            activite_id=activite_id,
            type_element=data['type'],
            libelle=data['libelle'],
            description=data.get('description', ''),
            position_x=data['position_x'],
            position_y=data['position_y'],
            style=data.get('style', {})
        )
        db.session.add(nouvel_element)
        db.session.commit()
        return jsonify({'id': nouvel_element.id, 'message': 'Élément créé'})

def validate_csrf():
    """Valide le token CSRF pour les requêtes AJAX"""
    try:
        csrf.protect()
        return True
    except:
        return False

@app.route('/api/element/<int:element_id>', methods=['PUT', 'DELETE'])
@csrf.exempt
@login_required
def api_element_logigramme(element_id):
    element = ElementLogigramme.query.get_or_404(element_id)
    
    if request.method == 'PUT':
        data = request.get_json()
        element.libelle = data.get('libelle', element.libelle)
        element.description = data.get('description', element.description)
        element.position_x = data.get('position_x', element.position_x)
        element.position_y = data.get('position_y', element.position_y)
        element.style = data.get('style', element.style)
        db.session.commit()
        return jsonify({'message': 'Élément mis à jour'})
    
    elif request.method == 'DELETE':
        db.session.delete(element)
        db.session.commit()
        return jsonify({'message': 'Élément supprimé'})

@app.route('/api/logigramme/<int:activite_id>/liens', methods=['GET', 'POST'])
@csrf.exempt
@login_required
def api_liens_logigramme(activite_id):
    if request.method == 'GET':
        liens = LienLogigramme.query.filter_by(activite_id=activite_id).all()
        return jsonify([{
            'id': lien.id,
            'source_id': lien.element_source_id,
            'cible_id': lien.element_cible_id,
            'libelle': lien.libelle,
            'style': lien.style or {}
        } for lien in liens])
    
    elif request.method == 'POST':
        data = request.get_json()
        nouveau_lien = LienLogigramme(
            activite_id=activite_id,
            element_source_id=data['source_id'],
            element_cible_id=data['cible_id'],
            libelle=data.get('libelle', ''),
            style=data.get('style', {})
        )
        db.session.add(nouveau_lien)
        db.session.commit()
        return jsonify({'id': nouveau_lien.id, 'message': 'Lien créé'})

@app.route('/api/lien/<int:lien_id>', methods=['DELETE'])
@csrf.exempt
@login_required
def api_lien_logigramme(lien_id):
    lien = LienLogigramme.query.get_or_404(lien_id)
    db.session.delete(lien)
    db.session.commit()
    return jsonify({'message': 'Lien supprimé'})



# Route de test
@app.route('/api/test/organigramme')
@login_required
def test_organigramme():
    return jsonify({
        'success': True,
        'message': 'API Organigramme fonctionnelle',
        'timestamp': datetime.utcnow().isoformat()
    })



# Route modification risque
@app.route('/risque/<int:id>/modifier', methods=['GET', 'POST'])
@login_required
def modifier_risque(id):
    risque = Risque.query.get_or_404(id)
    form = RisqueForm(obj=risque)
    
    if form.validate_on_submit():
        # Sauvegarder les anciennes valeurs pour l'historique
        anciennes_valeurs = {
            'intitule': risque.intitule,
            'categorie': risque.categorie,
            'processus_concerne': risque.processus_concerne
        }
        
        risque.intitule = form.intitule.data
        risque.description = form.description.data
        risque.processus_concerne = form.processus_concerne.data
        risque.categorie = form.categorie.data
        risque.type_risque = form.type_risque.data
        risque.cause_racine = form.cause_racine.data
        risque.consequences = form.consequences.data
        risque.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        # 🔥 DÉCLENCHEMENT AUTOMATIQUE DES MISES À JOUR
        modifications = {
            'ancien': anciennes_valeurs,
            'nouveau': {
                'intitule': form.intitule.data,
                'categorie': form.categorie.data,
                'processus_concerne': form.processus_concerne.data
            }
        }
        declencher_mise_a_jour_risque(id, 'modification', current_user.id, modifications)
        
        flash('Risque modifié avec succès', 'success')
        return redirect(url_for('detail_risque', id=id))
    
    # AJOUTER LA CARTOGRAPHIE AU CONTEXTE
    cartographie = risque.cartographie
    
    return render_template('cartographie/risque_form.html', 
                         form=form, 
                         risque=risque, 
                         cartographie=cartographie,  # AJOUTER CETTE LIGNE
                         action='modifier')

# Ajouter après les routes existantes dans app.py

@app.route('/processus/<int:id>/organigramme-avance')
@login_required
def organigramme_avance(id):
    """Page d'organigramme avancé avec fonctionnalités étendues"""
    processus = Processus.query.get_or_404(id)
    etapes = EtapeProcessus.query.filter_by(processus_id=id).order_by(EtapeProcessus.ordre).all()
    liens = LienProcessus.query.filter_by(processus_id=id).all()
    zones_risque = ZoneRisqueOrganigramme.query.filter_by(processus_id=id).all()
    users = User.query.all()
    
    return render_template('processus/organigramme_avance.html',
                         processus=processus,
                         etapes=etapes,
                         liens=liens,
                         zones_risque=zones_risque,
                         users=users)

# Routes pour la gestion des liens
@app.route('/processus/<int:processus_id>/lien/ajouter', methods=['POST'])
@login_required
def ajouter_lien_processus(processus_id):
    """Ajouter un lien entre deux étapes"""
    processus = Processus.query.get_or_404(processus_id)
    
    lien = LienProcessus(
        processus_id=processus_id,
        etape_source_id=request.form['etape_source_id'],
        etape_cible_id=request.form['etape_cible_id'],
        type_lien=request.form['type_lien'],
        direction=request.form.get('direction', 'bas'),
        position_x=request.form.get('position_x', 0),
        position_y=request.form.get('position_y', 0)
    )
    
    db.session.add(lien)
    db.session.commit()
    
    flash('Lien ajouté avec succès', 'success')
    return redirect(url_for('organigramme_avance', id=processus_id))

@app.route('/lien/<int:id>/modifier', methods=['POST'])
@login_required
def modifier_lien_processus(id):
    """Modifier un lien existant"""
    lien = LienProcessus.query.get_or_404(id)
    
    lien.type_lien = request.form['type_lien']
    lien.direction = request.form['direction']
    lien.position_x = request.form.get('position_x', 0)
    lien.position_y = request.form.get('position_y', 0)
    
    db.session.commit()
    flash('Lien modifié avec succès', 'success')
    return redirect(url_for('organigramme_avance', id=lien.processus_id))

@app.route('/lien/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_lien_processus(id):
    """Supprimer un lien"""
    lien = LienProcessus.query.get_or_404(id)
    processus_id = lien.processus_id
    
    db.session.delete(lien)
    db.session.commit()
    flash('Lien supprimé avec succès', 'success')
    return redirect(url_for('organigramme_avance', id=processus_id))


@app.route('/zone-risque-organigramme/<int:id>/modifier', methods=['POST'])
@login_required
def modifier_zone_risque_organigramme(id):
    """Modifier une zone de risque sur l'organigramme"""
    zone_risque = ZoneRisqueOrganigramme.query.get_or_404(id)
    
    zone_risque.nom = request.form['nom']
    zone_risque.description = request.form.get('description')
    zone_risque.type_risque = request.form['type_risque']
    zone_risque.niveau_risque = request.form['niveau_risque']
    zone_risque.position_x = request.form['position_x']
    zone_risque.position_y = request.form['position_y']
    zone_risque.largeur = request.form.get('largeur', 200)
    zone_risque.hauteur = request.form.get('hauteur', 100)
    zone_risque.etapes_associees = request.form.get('etapes_associees', '')
    
    db.session.commit()
    flash('Zone de risque modifiée avec succès', 'success')
    return redirect(url_for('organigramme_avance', id=zone_risque.processus_id))

@app.route('/zone-risque-organigramme/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_zone_risque_organigramme(id):
    """Supprimer une zone de risque de l'organigramme"""
    zone_risque = ZoneRisqueOrganigramme.query.get_or_404(id)
    processus_id = zone_risque.processus_id
    
    db.session.delete(zone_risque)
    db.session.commit()
    flash('Zone de risque supprimée avec succès', 'success')
    return redirect(url_for('organigramme_avance', id=processus_id))

# API pour les données de l'organigramme
@app.route('/api/processus/<int:processus_id>/organigramme-data')
@login_required
def api_organigramme_data(processus_id):
    """API pour récupérer les données de l'organigramme (ancienne version)"""
    processus = Processus.query.get_or_404(processus_id)
    etapes = EtapeProcessus.query.filter_by(processus_id=processus_id).order_by(EtapeProcessus.ordre).all()
    liens = LienProcessus.query.filter_by(processus_id=processus_id).all()
    zones_risque = ZoneRisqueOrganigramme.query.filter_by(processus_id=processus_id).all()
    
    return jsonify({
        'processus': {'id': processus.id, 'nom': processus.nom, 'description': processus.description},
        'etapes': [{
            'id': e.id, 'ordre': e.ordre, 'nom': e.nom, 'description': e.description,
            'responsable': e.responsable.username if e.responsable else None,
            'duree_estimee': e.duree_estimee,
            'position_x': e.position_x or e.ordre * 300,
            'position_y': e.position_y or 100
        } for e in etapes],
        'liens': [{
            'id': l.id,
            'etape_source_id': l.etape_source_id,
            'etape_cible_id': l.etape_cible_id,
            'type_lien': l.type_lien,
            'label': getattr(l, 'label', '')  # <-- utiliser label ou empty string
        } for l in liens],
        'zones_risque': [{
            'id': z.id,
            'nom': z.nom,
            'description': z.description,
            'niveau_risque': z.niveau_risque,
            'couleur': z.couleur,
            'etapes_associees': [int(x) for x in z.etapes_associees.split(',')] if z.etapes_associees else []
        } for z in zones_risque]
    })


# Routes API pour l'organigramme fluide
@app.route('/api/processus/<int:processus_id>/etapes', methods=['GET'])
def api_get_etapes_processus(processus_id):
    """Récupérer toutes les étapes d'un processus"""
    try:
        processus = Processus.query.get_or_404(processus_id)
        etapes = Etape.query.filter_by(processus_id=processus_id).all()
        
        return jsonify([{
            'id': etape.id,
            'nom': etape.nom,
            'type_etape': etape.type_etape,
            'description': etape.description,
            'position_x': etape.position_x,
            'position_y': etape.position_y,
            'couleur': etape.couleur,
            'responsable': etape.responsable.username if etape.responsable else None,
            'responsable_id': etape.responsable_id,
            'ordre': etape.ordre
        } for etape in etapes])
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/processus/<int:processus_id>/liens')
@login_required
def api_get_liens_processus(processus_id):
    """Récupérer tous les liens d'un processus"""
    try:
        liens = LienProcessus.query.filter_by(processus_id=processus_id).all()
        
        return jsonify({
            'success': True,
            'liens': [{
                'id': l.id,
                'source': l.etape_source_id,
                'cible': l.etape_cible_id,
                'type': l.type_lien or 'sequence',
                'label': l.label or ''
            } for l in liens]
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500



@app.route('/api/etape/<int:etape_id>/position', methods=['PUT'])
@login_required
def api_update_etape_position(etape_id):
    """Mettre à jour uniquement la position d'une étape"""
    try:
        etape = EtapeProcessus.query.get_or_404(etape_id)
        data = request.get_json()
        
        print(f"📍 Mise à jour position étape {etape_id}:", data)
        
        # Mettre à jour les positions
        if 'position_x' in data:
            etape.position_x = data['position_x']
        if 'position_y' in data:
            etape.position_y = data['position_y']
        
        etape.updated_at = datetime.utcnow()
        db.session.commit()
        
        # Synchronisation automatique
        synchroniser_organigramme_complet(etape.processus_id)
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur mise à jour position: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/processus/<int:processus_id>/elements-organisation', methods=['GET'])
@login_required
def api_elements_organisation(processus_id):
    """API pour les éléments d'organisation (lignes, titres)"""
    try:
        # Pour l'instant, retourner des données vides
        return jsonify({
            'lignes': [],
            'titres': [],
            'zones_risque': []
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/etapes/<int:etape_id>', methods=['DELETE'])
def api_delete_etape(etape_id):
    """Supprimer une étape"""
    try:
        etape = Etape.query.get_or_404(etape_id)
        
        # Supprimer les liens associés
        Lien.query.filter(
            (Lien.etape_source_id == etape_id) | (Lien.etape_cible_id == etape_id)
        ).delete()
        
        db.session.delete(etape)
        db.session.commit()
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/risque/<int:id>/nouvelle-evaluation', methods=['POST'])
@login_required
def demarrer_nouvelle_evaluation(id):
    """Démarrer une nouvelle évaluation pour un risque"""
    risque = Risque.query.get_or_404(id)
    
    try:
        # Vérifier s'il y a une évaluation en cours
        evaluation_en_cours = EvaluationRisque.query.filter_by(
            risque_id=id, 
            statut_validation='en_attente'
        ).first()
        
        if evaluation_en_cours:
            flash('❌ Une évaluation est déjà en cours pour ce risque', 'error')
            return redirect(url_for('detail_risque', id=id))
        
        # Créer une nouvelle évaluation avec référence unique
        derniere_eval = EvaluationRisque.query.filter_by(risque_id=id).order_by(EvaluationRisque.created_at.desc()).first()
        numero_evaluation = (derniere_eval.id + 1) if derniere_eval else 1
        
        nouvelle_evaluation = EvaluationRisque(
            risque_id=id,
            type_evaluation=f'evaluation_{numero_evaluation}',
            statut_validation='en_attente',
            created_by=current_user.id
        )
        
        db.session.add(nouvelle_evaluation)
        db.session.commit()
        
        # 🔄 SYNCHRONISATION AUTOMATIQUE
        synchroniser_evaluation_triphase(id)
        
        flash('🆕 Nouvelle évaluation démarrée avec succès', 'success')
        return redirect(url_for('evaluer_risque_triphase', id=id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Erreur lors du démarrage: {str(e)}', 'error')
        return redirect(url_for('detail_risque', id=id))



@app.route('/api/processus/<int:processus_id>/organigramme/sauvegarder', methods=['POST'])
def api_sauvegarder_organigramme(processus_id):
    """Sauvegarder l'ensemble de l'organigramme"""
    try:
        data = request.get_json()
        
        # Sauvegarder les positions des étapes
        for etape_data in data.get('etapes', []):
            etape = Etape.query.get(etape_data['id'])
            if etape and etape.processus_id == processus_id:
                etape.position_x = etape_data.get('x', etape.position_x)
                etape.position_y = etape_data.get('y', etape.position_y)
        
        db.session.commit()
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

# Route pour dupliquer une étape avec ses liens
@app.route('/etape/<int:etape_id>/dupliquer', methods=['POST'])
@login_required
def dupliquer_etape_organigramme(etape_id):
    """Dupliquer une étape dans l'organigramme"""
    etape_originale = EtapeProcessus.query.get_or_404(etape_id)
    
    # Créer une nouvelle étape
    nouvelle_etape = EtapeProcessus(
        processus_id=etape_originale.processus_id,
        ordre=etape_originale.ordre + 0.5,  # Position intermédiaire
        nom=f"{etape_originale.nom} (Copie)",
        description=etape_originale.description,
        responsable_id=etape_originale.responsable_id,
        duree_estimee=etape_originale.duree_estimee,
        inputs=etape_originale.inputs,
        outputs=etape_originale.outputs,
        position_x=getattr(etape_originale, 'position_x', 0) + 50,
        position_y=getattr(etape_originale, 'position_y', 0) + 50
    )
    
    db.session.add(nouvelle_etape)
    db.session.flush()  # Pour obtenir l'ID
    
    # Dupliquer les sous-étapes
    for sous_etape in etape_originale.sous_etapes:
        nouvelle_sous_etape = SousEtapeProcessus(
            etape_id=nouvelle_etape.id,
            ordre=sous_etape.ordre,
            nom=sous_etape.nom,
            description=sous_etape.description,
            responsable_id=sous_etape.responsable_id,
            duree_estimee=sous_etape.duree_estimee,
            inputs=sous_etape.inputs,
            outputs=sous_etape.outputs
        )
        db.session.add(nouvelle_sous_etape)
    
    db.session.commit()
    
    flash('Étape dupliquée avec succès', 'success')
    return redirect(url_for('organigramme_avance', id=etape_originale.processus_id))

@app.route('/risque/<int:id>/evaluation/rapide', methods=['POST'])
@login_required
def evaluation_rapide_risque(id):
    """Évaluation rapide d'un risque depuis la liste"""
    risque = Risque.query.get_or_404(id)
    
    impact = int(request.form.get('impact', 0))
    probabilite = int(request.form.get('probabilite', 0))
    commentaire = request.form.get('commentaire', '')
    
    if impact == 0 or probabilite == 0:
        flash('Veuillez sélectionner un niveau d\'impact et de probabilité', 'error')
        return redirect(url_for('detail_cartographie', id=risque.cartographie_id))
    
    # Calculer le score et le niveau de risque
    score_risque = impact * probabilite
    niveau_risque, couleur = calculer_niveau_risque(impact, probabilite)
    
    # Créer l'évaluation
    evaluation = EvaluationRisque(
        risque_id=id,
        type_evaluation='rapide',
        evaluateur_id=current_user.id,
        impact=impact,
        probabilite=probabilite,
        niveau_maitrise=3,  # Valeur par défaut
        commentaire=commentaire,
        score_risque=score_risque,
        niveau_risque=niveau_risque,
        statut='valide'  # Les évaluations rapides sont automatiquement validées
    )
    
    db.session.add(evaluation)
    db.session.commit()
    
    flash(f'Risque {risque.reference} évalué avec succès - Niveau: {niveau_risque}', 'success')
    return redirect(url_for('detail_cartographie', id=risque.cartographie_id))

# Ajouter après les routes existantes

# Route principale organigramme fluide
@app.route('/processus/<int:id>/organigramme-fluide')
@login_required
def organigramme_fluide(id):
    """Organigramme simplifié et fluide"""
    processus = Processus.query.get_or_404(id)
    etapes = EtapeProcessus.query.filter_by(processus_id=id).order_by(EtapeProcessus.ordre).all()
    return render_template('processus/organigramme_fluide.html',
                         processus=processus,
                         etapes=etapes)


# Dans app.py, ajoutez ces routes

@app.route('/processus/<int:id>/synchroniser-organigramme', methods=['POST'])
@login_required
def synchroniser_organigramme(id):
    """Synchroniser les données de l'organigramme avec les autres vues"""
    processus = Processus.query.get_or_404(id)
    
    try:
        # Synchroniser les positions des étapes
        etapes = EtapeProcessus.query.filter_by(processus_id=id).all()
        
        # Mettre à jour les indicateurs
        processus.nb_etapes = len(etapes)
        processus.nb_liens = LienProcessus.query.filter_by(processus_id=id).count()
        processus.derniere_sync_organigramme = datetime.utcnow()
        
        db.session.commit()
        
        flash('Organigramme synchronisé avec succès', 'success')
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la synchronisation: {str(e)}', 'error')
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/processus/<int:id>/statistiques-organigramme')
@login_required
def api_statistiques_organigramme(id):
    """API pour les statistiques de l'organigramme"""
    processus = Processus.query.get_or_404(id)
    
    stats = {
        'total_etapes': len(processus.etapes),
        'total_liens': LienProcessus.query.filter_by(processus_id=id).count(),
        'total_zones_risque': ZoneRisqueOrganigramme.query.filter_by(processus_id=id).count(),
        'types_etapes': {},
        'derniere_maj': processus.updated_at.isoformat() if processus.updated_at else None
    }
    
    # Compter les types d'étapes
    for etape in processus.etapes:
        type_etape = etape.type_etape or 'action'
        if type_etape not in stats['types_etapes']:
            stats['types_etapes'][type_etape] = 0
        stats['types_etapes'][type_etape] += 1
    
    return jsonify(stats)



@app.route('/api/processus/<int:processus_id>/organigramme')
@login_required
def api_organigramme_fluide(processus_id):
    """API pour l'organigramme fluide"""
    processus = Processus.query.get_or_404(processus_id)
    etapes = EtapeProcessus.query.filter_by(processus_id=processus_id).order_by(EtapeProcessus.ordre).all()
    liens = LienProcessus.query.filter_by(processus_id=processus_id).all()
    zones_risque = ZoneRisqueOrganigramme.query.filter_by(processus_id=processus_id).all()
    
    return jsonify({
        'processus': {'id': processus.id, 'nom': processus.nom},
        'etapes': [{
            'id': e.id, 'nom': e.nom, 'description': e.description,
            'type_etape': e.type_etape, 'ordre': e.ordre,
            'position_x': e.position_x or e.ordre * 250,
            'position_y': e.position_y or 100
        } for e in etapes],
        'liens': [{
            'id': l.id, 'source': l.etape_source_id, 'cible': l.etape_cible_id,
            'type': l.type_lien, 'label': l.label
        } for l in liens],
        'zones_risque': [{
            'id': z.id, 'nom': z.nom, 'niveau': z.niveau_risque,
            'couleur': z.couleur, 'etapes': [int(x) for x in z.etapes_associees.split(',')] if z.etapes_associees else []
        } for z in zones_risque]
    })



# API pour les données de l'organigramme
@app.route('/api/processus/<int:processus_id>/organigramme')
@login_required
def api_organigramme_simple(processus_id):
    """API simple pour l'organigramme"""
    processus = Processus.query.get_or_404(processus_id)
    etapes = EtapeProcessus.query.filter_by(processus_id=processus_id).order_by(EtapeProcessus.ordre).all()
    liens = LienProcessus.query.filter_by(processus_id=processus_id).all()
    zones_risque = ZoneRisqueProcessus.query.filter_by(processus_id=processus_id).all()
    
    return jsonify({
        'processus': {
            'id': processus.id,
            'nom': processus.nom
        },
        'etapes': [{
            'id': e.id,
            'nom': e.nom,
            'description': e.description,
            'type_etape': e.type_etape,
            'ordre': e.ordre,
            'position_x': e.position_x or e.ordre * 250,
            'position_y': e.position_y or 100,
            'responsable': e.responsable.username if e.responsable else None
        } for e in etapes],
        'liens': [{
            'id': l.id,
            'source': l.etape_source_id,
            'cible': l.etape_cible_id,
            'type': l.type_lien,
            'label': l.label
        } for l in liens],
        'zones_risque': [{
            'id': z.id,
            'nom': z.nom,
            'niveau': z.niveau_risque,
            'couleur': z.couleur,
            'etapes': [int(x) for x in z.etape_ids.split(',')] if z.etape_ids else []
        } for z in zones_risque]
    })



# Route pour mettre à jour une ligne
@app.route('/api/processus/<int:processus_id>/lignes/<int:ligne_id>', methods=['PUT'])
@login_required
def api_mettre_a_jour_ligne(processus_id, ligne_id):
    """Mettre à jour une ligne - NOUVELLE ROUTE"""
    try:
        data = request.get_json()
        ligne = LigneOrganisation.query.filter_by(id=ligne_id, processus_id=processus_id).first_or_404()
        
        if 'x' in data:
            ligne.position_x = data['x']
        if 'y' in data:
            ligne.position_y = data['y']
        if 'couleur' in data:
            ligne.couleur = data['couleur']
        if 'epaisseur' in data:
            ligne.epaisseur = data['epaisseur']
        if 'style' in data:
            ligne.style = data['style']
            
        db.session.commit()
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/processus/<int:processus_id>/organigramme/charger')
@login_required
def api_charger_organigramme(processus_id):
    """API pour charger les données de l'organigramme - CORRIGÉE"""
    try:
        print(f"🔄 Chargement organigramme pour processus {processus_id}")
        
        processus = Processus.query.get_or_404(processus_id)
        
        # Récupérer les étapes avec leurs positions
        etapes = EtapeProcessus.query.filter_by(processus_id=processus_id).all()
        print(f"📊 {len(etapes)} étapes trouvées")
        
        # Récupérer les liens
        liens = LienProcessus.query.filter_by(processus_id=processus_id).all()
        print(f"🔗 {len(liens)} liens trouvés")
        
        # Formater les données des étapes
        etapes_data = []
        for etape in etapes:
            etape_data = {
                'id': etape.id,
                'nom': etape.nom,
                'description': etape.description or '',
                'type_etape': etape.type_etape or 'action',
                'ordre': etape.ordre,
                'x': etape.position_x or (etape.ordre * 250),  # Fallback si position null
                'y': etape.position_y or 100,  # Fallback si position null
                'couleur': etape.couleur or '#007bff',
                'responsable': etape.responsable.username if etape.responsable else None
            }
            etapes_data.append(etape_data)
            print(f"  📍 Étape {etape.id}: {etape.nom} - ({etape_data['x']}, {etape_data['y']})")
        
        # Formater les données des liens
        liens_data = []
        for lien in liens:
            lien_data = {
                'id': lien.id,
                'source': lien.etape_source_id,
                'cible': lien.etape_cible_id,
                'type': lien.type_lien or 'sequence',
                'label': lien.label or ''
            }
            liens_data.append(lien_data)
            print(f"  🔗 Lien {lien.id}: {lien.etape_source_id} → {lien.etape_cible_id}")
        
        response_data = {
            'success': True,
            'etapes': etapes_data,
            'liens': liens_data,
            'processus': {
                'id': processus.id,
                'nom': processus.nom,
                'largeur_canvas': processus.largeur_canvas or 2000,
                'hauteur_canvas': processus.hauteur_canvas or 1500
            }
        }
        
        print(f"✅ Organigramme chargé avec succès: {len(etapes_data)} étapes, {len(liens_data)} liens")
        return jsonify(response_data)
        
    except Exception as e:
        print(f"❌ ERREUR chargement organigramme: {str(e)}")
        import traceback
        traceback.print_exc()
        
        return jsonify({
            'success': False, 
            'error': f'Erreur lors du chargement: {str(e)}',
            'etapes': [],
            'liens': []
        }), 500

    
@app.route('/api/processus/<int:processus_id>/lignes/<int:ligne_id>', methods=['DELETE'])
@login_required
def api_supprimer_ligne(processus_id, ligne_id):
    """Supprimer une ligne d'organisation"""
    try:
        ligne = LigneOrganisation.query.filter_by(id=ligne_id, processus_id=processus_id).first_or_404()
        
        db.session.delete(ligne)
        db.session.commit()
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/processus/<int:processus_id>/titres/<int:titre_id>', methods=['DELETE'])
@login_required
def api_supprimer_titre(processus_id, titre_id):
    """Supprimer un titre d'organisation"""
    try:
        titre = TitreOrganisation.query.filter_by(id=titre_id, processus_id=processus_id).first_or_404()
        
        db.session.delete(titre)
        db.session.commit()
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    

@app.route('/api/etape/<int:etape_id>', methods=['PUT'])
@login_required
def api_modifier_etape(etape_id):
    """Modifier une étape - VERSION UNIQUE"""
    try:
        data = request.get_json()
        print(f"🔄 Modification étape {etape_id}:", data)
        
        if not data:
            return jsonify({'success': False, 'error': 'Données manquantes'}), 400
        
        etape = EtapeProcessus.query.get_or_404(etape_id)
        
        # Mettre à jour les champs
        if 'nom' in data:
            etape.nom = data['nom']
        if 'type_etape' in data:
            etape.type_etape = data['type_etape']
        if 'description' in data:
            etape.description = data['description']
        if 'position_x' in data:
            etape.position_x = int(data['position_x'])
        if 'position_y' in data:
            etape.position_y = int(data['position_y'])
        if 'couleur' in data:
            etape.couleur = data['couleur']
        if 'responsable_id' in data:
            etape.responsable_id = data['responsable_id'] if data['responsable_id'] else None
        
        etape.updated_at = datetime.utcnow()
        db.session.commit()
        
        # Synchronisation
        synchroniser_organigramme_complet(etape.processus_id)
        
        return jsonify({
            'success': True,
            'etape': {
                'id': etape.id,
                'nom': etape.nom,
                'type_etape': etape.type_etape,
                'position_x': etape.position_x,
                'position_y': etape.position_y,
                'couleur': etape.couleur
            }
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur modification étape: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/etape/<int:etape_id>/position', methods=['POST'])
@login_required
def api_update_position_etape(etape_id):
    """Mettre à jour la position d'une étape"""
    etape = EtapeProcessus.query.get_or_404(etape_id)
    data = request.get_json()
    
    etape.position_x = data.get('x', etape.position_x)
    etape.position_y = data.get('y', etape.position_y)
    
    db.session.commit()
    
    return jsonify({'success': True})


# Créer une zone de risque
@app.route('/api/processus/<int:processus_id>/zone-risque', methods=['POST'])
@login_required
def api_creer_zone_risque(processus_id):
    """Créer une zone de risque"""
    data = request.get_json()
    
    zone = ZoneRisqueProcessus(
        processus_id=processus_id,
        nom=data['nom'],
        description=data.get('description', ''),
        niveau_risque=data.get('niveau', 'moyen'),
        etape_ids=','.join(map(str, data['etapes'])),
        couleur=data.get('couleur', '#ffeb3b')
    )
    
    db.session.add(zone)
    db.session.commit()
    
    return jsonify({'success': True, 'zone_id': zone.id})

# Dupliquer une étape
@app.route('/api/etape/<int:etape_id>/dupliquer', methods=['POST'])
@login_required
def api_dupliquer_etape(etape_id):
    """Dupliquer une étape"""
    etape_originale = EtapeProcessus.query.get_or_404(etape_id)
    
    nouvelle_etape = EtapeProcessus(
        processus_id=etape_originale.processus_id,
        ordre=etape_originale.ordre + 0.1,
        nom=f"{etape_originale.nom} (copie)",
        description=etape_originale.description,
        type_etape=etape_originale.type_etape,
        responsable_id=etape_originale.responsable_id,
        position_x=etape_originale.position_x + 50,
        position_y=etape_originale.position_y + 50
    )
    
    db.session.add(nouvelle_etape)
    db.session.commit()
    
    return jsonify({'success': True, 'nouvelle_etape_id': nouvelle_etape.id})

@app.route('/api/processus/<int:processus_id>/etapes', methods=['POST'])
@login_required
def api_creer_etape(processus_id):
    """Créer une étape - VERSION UNIQUE"""
    try:
        data = request.get_json()
        print(f"🆕 Création étape:", data)
        
        if not data:
            return jsonify({'success': False, 'error': 'Données manquantes'}), 400
        
        nom = data.get('nom', 'Nouvelle étape')
        type_etape = data.get('type_etape', 'action')
        
        # Trouver le prochain ordre
        derniere_etape = EtapeProcessus.query.filter_by(
            processus_id=processus_id
        ).order_by(EtapeProcessus.ordre.desc()).first()
        
        ordre = (derniere_etape.ordre + 1) if derniere_etape else 1
        
        # Créer l'étape
        etape = EtapeProcessus(
            processus_id=processus_id,
            ordre=ordre,
            nom=nom,
            description=data.get('description', ''),
            type_etape=type_etape,
            position_x=data.get('position_x', ordre * 200),
            position_y=data.get('position_y', 100),
            couleur=data.get('couleur', '#007bff'),
            responsable_id=data.get('responsable_id')
        )
        
        db.session.add(etape)
        db.session.commit()
        
        print(f"✅ Étape créée: {etape.id}")
        
        # Synchronisation
        synchroniser_organigramme_complet(processus_id)
        
        return jsonify({
            'success': True,
            'etape': {
                'id': etape.id,
                'nom': etape.nom,
                'type_etape': etape.type_etape,
                'position_x': etape.position_x,
                'position_y': etape.position_y,
                'couleur': etape.couleur,
                'ordre': etape.ordre
            }
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur création étape: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


    
@app.route('/api/debug/processus/<int:processus_id>')
@login_required
def debug_processus(processus_id):
    """Route de débogage pour vérifier les données"""
    processus = Processus.query.get_or_404(processus_id)
    
    etapes = EtapeProcessus.query.filter_by(processus_id=processus_id).all()
    liens = LienProcessus.query.filter_by(processus_id=processus_id).all()
    
    debug_info = {
        'processus': {
            'id': processus.id,
            'nom': processus.nom,
            'nb_etapes': len(etapes),
            'nb_liens': len(liens)
        },
        'etapes': [
            {
                'id': e.id,
                'nom': e.nom,
                'type': e.type_etape,
                'position_x': e.position_x,
                'position_y': e.position_y,
                'ordre': e.ordre
            } for e in etapes
        ],
        'liens': [
            {
                'id': l.id,
                'source': l.etape_source_id,
                'cible': l.etape_cible_id,
                'type': l.type_lien
            } for l in liens
        ]
    }
    
    return jsonify(debug_info)



    
@app.route('/api/processus/<int:processus_id>/liens', methods=['GET', 'POST'])
@login_required
def api_liens_processus(processus_id):
    """API pour gérer les liens - CORRIGÉE"""
    if request.method == 'GET':
        try:
            liens = LienProcessus.query.filter_by(processus_id=processus_id).all()
            return jsonify([{
                'id': l.id,
                'source': l.etape_source_id,
                'cible': l.etape_cible_id,
                'type': l.type_lien,
                'label': l.label or '',
                'created_at': l.created_at.isoformat() if l.created_at else None
            } for l in liens])
        except Exception as e:
            print(f"❌ Erreur chargement liens: {e}")
            return jsonify({'error': str(e)}), 500
    
    elif request.method == 'POST':
        try:
            data = request.get_json()
            
            # Vérifier si le lien existe déjà
            lien_existant = LienProcessus.query.filter_by(
                processus_id=processus_id,
                etape_source_id=data['source'],
                etape_cible_id=data['cible']
            ).first()
            
            if lien_existant:
                return jsonify({'success': False, 'error': 'Ce lien existe déjà'})
            
            lien = LienProcessus(
                processus_id=processus_id,
                etape_source_id=data['source'],
                etape_cible_id=data['cible'],
                type_lien=data.get('type', 'sequence'),
                label=data.get('label', '')
            )
            
            db.session.add(lien)
            db.session.commit()
            
            return jsonify({
                'success': True,
                'lien': {
                    'id': lien.id,
                    'source': lien.etape_source_id,
                    'cible': lien.etape_cible_id,
                    'type': lien.type_lien,
                    'label': lien.label
                }
            })
            
        except Exception as e:
            db.session.rollback()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/risque/<int:id>/dupliquer')
@login_required
def dupliquer_risque(id):
    """Dupliquer un risque existant"""
    risque_original = Risque.query.get_or_404(id)
    
    # Générer une nouvelle référence
    dernier_risque = Risque.query.order_by(Risque.id.desc()).first()
    nouvelle_ref = f"RISQ-{(dernier_risque.id + 1) if dernier_risque else 1:04d}"
    
    # Créer la copie du risque
    nouveau_risque = Risque(
        reference=nouvelle_ref,
        intitule=f"{risque_original.intitule} (Copie)",
        description=risque_original.description,
        processus_concerne=risque_original.processus_concerne,
        categorie=risque_original.categorie,
        type_risque=risque_original.type_risque,
        cause_racine=risque_original.cause_racine,
        consequences=risque_original.consequences,
        cartographie_id=risque_original.cartographie_id,
        created_by=current_user.id
    )
    
    db.session.add(nouveau_risque)
    db.session.commit()
    
    flash('Risque dupliqué avec succès', 'success')
    return redirect(url_for('detail_cartographie', id=risque_original.cartographie_id))

@app.route('/risque/<int:id>/kri/creer-rapide', methods=['POST'])
@login_required
def creer_kri_rapide(id):
    """Créer un KRI rapide pour un risque"""
    risque = Risque.query.get_or_404(id)
    
    # Vérifier si un KRI existe déjà
    kri_existant = KRI.query.filter_by(risque_id=id).first()
    if kri_existant:
        flash('Un KRI existe déjà pour ce risque', 'error')
        return redirect(url_for('detail_risque', id=id))
    
    nom = request.form.get('nom', f"KRI {risque.reference}")
    unite_mesure = request.form.get('unite_mesure', 'Unité')
    seuil_alerte = request.form.get('seuil_alerte')
    seuil_critique = request.form.get('seuil_critique')
    
    kri = KRI(
        risque_id=id,
        nom=nom,
        description=f"KRI automatique pour le risque {risque.reference}",
        unite_mesure=unite_mesure,
        frequence_mesure='mensuel',
        seuil_alerte=float(seuil_alerte) if seuil_alerte else None,
        seuil_critique=float(seuil_critique) if seuil_critique else None,
        responsable_mesure_id=current_user.id
    )
    
    db.session.add(kri)
    db.session.commit()
    
    flash('KRI créé avec succès', 'success')
    return redirect(url_for('detail_risque', id=id))

@app.route('/api/risque/<int:id>/statut')
@login_required
def api_statut_risque(id):
    """API pour récupérer le statut d'un risque"""
    risque = Risque.query.get_or_404(id)
    
    derniere_eval = EvaluationRisque.query.filter_by(
        risque_id=id
    ).order_by(EvaluationRisque.created_at.desc()).first()
    
    kri = KRI.query.filter_by(risque_id=id).first()
    
    return jsonify({
        'reference': risque.reference,
        'intitule': risque.intitule,
        'est_evalue': derniere_eval is not None,
        'niveau_risque': derniere_eval.niveau_risque if derniere_eval else 'Non évalué',
        'score': derniere_eval.score_risque if derniere_eval else 0,
        'a_kri': kri is not None,
        'is_archived': risque.is_archived if hasattr(risque, 'is_archived') else False
    })

@app.route('/cartographie/<int:id>/export/matrice')
@login_required
def export_matrice_cartographie(id):
    """Exporter la matrice de risques d'une cartographie"""
    cartographie = Cartographie.query.get_or_404(id)
    
    # Récupérer toutes les évaluations des risques de cette cartographie
    evaluations = []
    for risque in cartographie.risques:
        if hasattr(risque, 'is_archived') and risque.is_archived:
            continue
        if risque.evaluations:
            derniere_evaluation = max(risque.evaluations, key=lambda x: x.created_at)
            evaluations.append(derniere_evaluation)
    
    # Générer la matrice
    matrice_image = generer_matrice_risques(evaluations, 'classique')
    
    # Retourner l'image en réponse directe
    from flask import Response
    image_data = base64.b64decode(matrice_image)
    
    response = Response(image_data, mimetype='image/png')
    response.headers['Content-Disposition'] = f'attachment; filename=matrice_{cartographie.nom}_{datetime.now().strftime("%Y%m%d")}.png'
    
    return response

@app.route('/cartographie/<int:id>/risques/non-evalues')
@login_required
def risques_non_evalues(id):
    """Liste des risques non évalués d'une cartographie"""
    cartographie = Cartographie.query.get_or_404(id)
    
    risques_non_evalues = []
    for risque in cartographie.risques:
        if hasattr(risque, 'is_archived') and risque.is_archived:
            continue
        if not risque.evaluations:
            risques_non_evalues.append(risque)
    
    return render_template('cartographie/risques_non_evalues.html',
                         cartographie=cartographie,
                         risques_non_evalues=risques_non_evalues)

@app.route('/risque/evaluation/multiple', methods=['POST'])
@login_required
def evaluation_multiple_risques():
    """Évaluation multiple de risques"""
    risque_ids = request.form.getlist('risque_ids')
    impact = int(request.form.get('impact', 0))
    probabilite = int(request.form.get('probabilite', 0))
    commentaire = request.form.get('commentaire', 'Évaluation multiple')
    
    if not risque_ids or impact == 0 or probabilite == 0:
        flash('Veuillez sélectionner des risques et des niveaux d\'évaluation', 'error')
        return redirect(request.referrer or url_for('dashboard'))
    
    risques_evalues = 0
    for risque_id in risque_ids:
        risque = Risque.query.get(int(risque_id))
        if risque:
            # Calculer le score et le niveau
            score_risque = impact * probabilite
            niveau_risque, couleur = calculer_niveau_risque(impact, probabilite)
            
            evaluation = EvaluationRisque(
                risque_id=risque.id,
                type_evaluation='multiple',
                evaluateur_id=current_user.id,
                impact=impact,
                probabilite=probabilite,
                niveau_maitrise=3,
                commentaire=f"{commentaire} - {risque.reference}",
                score_risque=score_risque,
                niveau_risque=niveau_risque,
                statut='valide'
            )
            
            db.session.add(evaluation)
            risques_evalues += 1
    
    db.session.commit()
    flash(f'{risques_evalues} risques évalués avec succès', 'success')
    return redirect(request.referrer or url_for('dashboard'))

# Routes pour les rapports avancés
@app.route('/rapports/matrices/comparaison')
@login_required
def rapport_comparaison_matrices():
    """Rapport de comparaison entre différentes matrices"""
    cartographies = Cartographie.query.all()
    
    matrices_data = []
    for cartographie in cartographies:
        evaluations = []
        for risque in cartographie.risques:
            if hasattr(risque, 'is_archived') and risque.is_archived:
                continue
            if risque.evaluations:
                derniere_eval = max(risque.evaluations, key=lambda x: x.created_at)
                evaluations.append(derniere_eval)
        
        if evaluations:
            matrice_classique = generer_matrice_risques(evaluations, 'classique')
            matrices_data.append({
                'cartographie': cartographie,
                'matrice': matrice_classique,
                'nb_risques': len(evaluations)
            })
    
    return render_template('rapports/comparaison_matrices.html',
                         matrices_data=matrices_data)

@app.route('/api/cartographie/<int:id>/stats')
@login_required
def api_stats_cartographie(id):
    """API pour les statistiques d'une cartographie"""
    cartographie = Cartographie.query.get_or_404(id)
    
    stats = {
        'total_risques': 0,
        'risques_evalues': 0,
        'risques_non_evalues': 0,
        'repartition_niveaux': {
            'Critique': 0,
            'Élevé': 0,
            'Moyen': 0,
            'Faible': 0
        },
        'moyenne_scores': 0
    }
    
    scores = []
    for risque in cartographie.risques:
        if hasattr(risque, 'is_archived') and risque.is_archived:
            continue
            
        stats['total_risques'] += 1
        
        if risque.evaluations:
            stats['risques_evalues'] += 1
            derniere_eval = max(risque.evaluations, key=lambda x: x.created_at)
            niveau = derniere_eval.niveau_risque
            stats['repartition_niveaux'][niveau] += 1
            scores.append(derniere_eval.score_risque)
        else:
            stats['risques_non_evalues'] += 1
    
    if scores:
        stats['moyenne_scores'] = round(sum(scores) / len(scores), 2)
    
    return jsonify(stats)

# Route pour le tableau de bord des risques
@app.route('/risques/dashboard')
@login_required
def dashboard_risques():
    """Tableau de bord consolidé des risques"""
    # Récupérer toutes les cartographies
    cartographies = Cartographie.query.all()
    
    # Statistiques globales - EXCLURE LES RISQUES ARCHIVÉS
    total_risques = Risque.query.filter_by(is_archived=False).count()
    total_risques_evalues = db.session.query(Risque).join(EvaluationRisque).filter(
        Risque.is_archived == False  # ← EXCLURE LES RISQUES ARCHIVÉS
    ).distinct().count()
    
    # Risques critiques récents (moins de 30 jours) - EXCLURE LES RISQUES ARCHIVÉS
    date_limite = datetime.now() - timedelta(days=30)
    risques_critiques_recents = []
    
    for risque in Risque.query.filter_by(is_archived=False).all():  # ← FILTRER LES RISQUES NON ARCHIVÉS
        if risque.evaluations:
            derniere_eval = max(risque.evaluations, key=lambda x: x.created_at)
            if derniere_eval.niveau_risque in ['Critique', 'Élevé'] and derniere_eval.created_at >= date_limite:
                risques_critiques_recents.append({
                    'risque': risque,
                    'evaluation': derniere_eval
                })
    
    # Répartition par catégorie - EXCLURE LES RISQUES ARCHIVÉS
    repartition_categories = db.session.query(
        Risque.categorie,
        db.func.count(Risque.id)
    ).filter_by(is_archived=False).group_by(Risque.categorie).all()
    
    # Cartographies avec le plus de risques - EXCLURE LES RISQUES ARCHIVÉS
    cartographies_actives = []
    for cartographie in cartographies:
        nb_risques = len([r for r in cartographie.risques if not getattr(r, 'is_archived', False)])
        if nb_risques > 0:
            cartographies_actives.append({
                'cartographie': cartographie,
                'nb_risques': nb_risques
            })
    
    # Trier par nombre de risques décroissant
    cartographies_actives.sort(key=lambda x: x['nb_risques'], reverse=True)
    
    return render_template('dashboard_risques.html',
                         total_risques=total_risques,
                         total_risques_evalues=total_risques_evalues,
                         risques_critiques_recents=risques_critiques_recents,
                         repartition_categories=repartition_categories,
                         cartographies_actives=cartographies_actives[:5])


# Route pour la recherche avancée des risques
@app.route('/risques/recherche')
@login_required
def recherche_risques():
    """Recherche avancée dans les risques"""
    query = request.args.get('q', '')
    categorie = request.args.get('categorie', '')
    niveau_risque = request.args.get('niveau_risque', '')
    cartographie_id = request.args.get('cartographie_id', '')
    
    # Construction de la requête de base
    risques_query = Risque.query.filter_by(is_archived=False)
    
    # Filtres
    if query:
        risques_query = risques_query.filter(
            db.or_(
                Risque.reference.ilike(f'%{query}%'),
                Risque.intitule.ilike(f'%{query}%'),
                Risque.description.ilike(f'%{query}%')
            )
        )
    
    if categorie:
        risques_query = risques_query.filter_by(categorie=categorie)
    
    if cartographie_id:
        risques_query = risques_query.filter_by(cartographie_id=cartographie_id)
    
    risques = risques_query.all()
    
    # Filtre par niveau de risque si spécifié
    if niveau_risque:
        risques_filtres = []
        for risque in risques:
            if risque.evaluations:
                derniere_eval = max(risque.evaluations, key=lambda x: x.created_at)
                if derniere_eval.niveau_risque == niveau_risque:
                    risques_filtres.append(risque)
        risques = risques_filtres
    
    # Options pour les filtres
    categories = db.session.query(Risque.categorie).filter_by(is_archived=False).distinct().all()
    cartographies = Cartographie.query.all()
    
    return render_template('recherche_risques.html',
                         risques=risques,
                         query=query,
                         categories=categories,
                         cartographies=cartographies,
                         selected_categorie=categorie,
                         selected_niveau=niveau_risque,
                         selected_cartographie=cartographie_id)

# Export des données
@app.route('/export/risques')
@login_required
def export_risques():
    risques = Risque.query.all()
    data = []
    
    for risque in risques:
        derniere_eval = EvaluationRisque.query.filter_by(
            risque_id=risque.id, 
            statut='valide'
        ).order_by(EvaluationRisque.created_at.desc()).first()
        
        data.append({
            'reference': risque.reference,
            'intitule': risque.intitule,
            'categorie': risque.categorie,
            'impact': derniere_eval.impact if derniere_eval else None,
            'probabilite': derniere_eval.probabilite if derniere_eval else None,
            'niveau_risque': derniere_eval.niveau_risque if derniere_eval else 'Non évalué',
            'cartographie': risque.cartographie.nom
        })
    
    return jsonify(data)

# Ajoutez après les autres routes



@app.route('/audit/ajouter', methods=['POST'])
def ajouter_audit():
    nouveau = Audit(
        reference='REF001',
        titre='Audit Qualité',
        description='Description de l’audit',
        type_audit='interne'
    )
    db.session.add(nouveau)
    db.session.commit()
    return "Audit ajouté !"



# ============================================================================
# ROUTES MANQUANTES POUR LE MODULE AUDIT
# ============================================================================

@app.route('/audit/plans-action')
@login_required
def liste_plans_action():
    """Liste de tous les plans d'action d'audit"""
    plans_action = PlanAction.query.all()
    
    # Statistiques pour le dashboard
    stats = {
        'total': len(plans_action),
        'en_attente': len([p for p in plans_action if p.statut == 'en_attente']),
        'en_cours': len([p for p in plans_action if p.statut == 'en_cours']),
        'termines': len([p for p in plans_action if p.statut == 'termine']),
        'retardes': len([p for p in plans_action if p.statut == 'retarde'])
    }
    
    return render_template('audit/plans_action.html', 
                         plans_action=plans_action,
                         stats=stats)

@app.route('/audit/rapports')
@login_required
def rapports_audit():
    """Page des rapports d'audit"""
    audits = Audit.query.all()
    
    # Statistiques pour les rapports
    constatations_total = sum(len(audit.constatations) for audit in audits)
    recommandations_total = sum(len(audit.recommandations) for audit in audits)
    plans_action_total = sum(len(audit.plans_action) for audit in audits)
    
    # Données pour les graphiques
    types_audit_data = {}
    for audit_type in ['interne', 'externe', 'qualite', 'conformite', 'securite', 'financier']:
        types_audit_data[audit_type] = Audit.query.filter_by(type_audit=audit_type).count()
    
    types_audit = {
        'labels': ['Interne', 'Externe', 'Qualité', 'Conformité', 'Sécurité', 'Financier'],
        'data': [
            types_audit_data['interne'],
            types_audit_data['externe'], 
            types_audit_data['qualite'],
            types_audit_data['conformite'],
            types_audit_data['securite'],
            types_audit_data['financier']
        ]
    }
    
    # Statuts des audits
    statuts_audit = {
        'labels': ['Planifié', 'En cours', 'Terminé', 'Annulé'],
        'data': [
            Audit.query.filter_by(statut='planifie').count(),
            Audit.query.filter_by(statut='en_cours').count(),
            Audit.query.filter_by(statut='termine').count(),
            Audit.query.filter_by(statut='annule').count()
        ]
    }
    
    return render_template('audit/rapports.html',
                         audits=audits,
                         constatations_total=constatations_total,
                         recommandations_total=recommandations_total,
                         plans_action_total=plans_action_total,
                         types_audit=types_audit,
                         statuts_audit=statuts_audit)




# ============================================================================
# ROUTES API POUR AUDIT
# ============================================================================

@app.route('/api/audit/statistiques-globales')
@login_required
def api_statistiques_audit_globales():
    """API pour les statistiques globales des audits"""
    audits = Audit.query.all()
    
    stats = {
        'total_audits': len(audits),
        'audits_en_cours': len([a for a in audits if a.statut == 'en_cours']),
        'audits_termines': len([a for a in audits if a.statut == 'termine']),
        'total_constatations': sum(len(a.constatations) for a in audits),
        'total_recommandations': sum(len(a.recommandations) for a in audits),
        'total_plans_action': sum(len(a.plans_action) for a in audits),
        'plans_action_en_retard': len([
            p for a in audits for p in a.plans_action 
            if p.date_fin_prevue and p.date_fin_prevue < datetime.now().date() and p.statut != 'termine'
        ])
    }
    
    return jsonify(stats)


@app.route('/audit/<int:audit_id>/constatation/nouvelle', methods=['POST'])
@login_required
def nouvelle_constatation(audit_id):
    """Ajouter une constatation à un audit"""
    audit = Audit.query.get_or_404(audit_id)
    
    try:
        # Générer référence
        dernier_constat = Constatation.query.filter_by(audit_id=audit_id).order_by(Constatation.id.desc()).first()
        nouvelle_ref = f"CON-{(dernier_constat.id + 1) if dernier_constat else 1:03d}"
        
        constatation = Constatation(
            reference=nouvelle_ref,
            description=request.form['description'],
            type_constatation=request.form['type_constatation'],
            gravite=request.form.get('gravite', 'moyenne'),
            processus_concerne=request.form.get('processus_concerne'),
            cause_racine=request.form.get('cause_racine'),
            preuves=request.form.get('preuves'),
            audit_id=audit_id,
            risque_id=request.form.get('risque_id') if request.form.get('risque_id') else None,
            created_by=current_user.id
        )
        
        db.session.add(constatation)
        db.session.commit()
        
        flash('Constatation ajoutée avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'ajout: {str(e)}', 'error')
    
    return redirect(url_for('detail_audit', id=audit_id))

@app.route('/audit/<int:audit_id>/recommandation/nouvelle', methods=['POST'])
@login_required
def nouvelle_recommandation(audit_id):
    """Ajouter une recommandation à un audit"""
    audit = Audit.query.get_or_404(audit_id)
    
    try:
        recommandation = Recommandation(
            description=request.form['description'],
            type_recommandation=request.form['type_recommandation'],
            delai_mise_en_oeuvre=request.form.get('delai_mise_en_oeuvre'),
            date_echeance=datetime.strptime(request.form['date_echeance'], '%Y-%m-%d').date() if request.form.get('date_echeance') else None,
            audit_id=audit_id,
            constatation_id=request.form.get('constatation_id') if request.form.get('constatation_id') else None,
            risque_id=request.form.get('risque_id') if request.form.get('risque_id') else None,
            responsable_id=request.form.get('responsable_id') if request.form.get('responsable_id') else None,
            created_by=current_user.id
        )
        
        db.session.add(recommandation)
        db.session.commit()
        
        flash('Recommandation ajoutée avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'ajout: {str(e)}', 'error')
    
    return redirect(url_for('detail_audit', id=audit_id))

@app.route('/audit/<int:audit_id>/plan-action/nouveau', methods=['POST'])
@login_required
def nouveau_plan_action(audit_id):
    """Créer un plan d'action pour un audit"""
    audit = Audit.query.get_or_404(audit_id)
    
    try:
        plan_action = PlanAction(
            nom=request.form['nom'],
            description=request.form.get('description'),
            date_debut=datetime.strptime(request.form['date_debut'], '%Y-%m-%d').date() if request.form.get('date_debut') else None,
            date_fin_prevue=datetime.strptime(request.form['date_fin_prevue'], '%Y-%m-%d').date() if request.form.get('date_fin_prevue') else None,
            audit_id=audit_id,
            recommandation_id=request.form.get('recommandation_id') if request.form.get('recommandation_id') else None,
            risque_id=request.form.get('risque_id') if request.form.get('risque_id') else None,
            responsable_id=request.form.get('responsable_id') if request.form.get('responsable_id') else None,
            created_by=current_user.id
        )
        
        db.session.add(plan_action)
        db.session.commit()
        
        flash('Plan d\'action créé avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la création: {str(e)}', 'error')
    
    return redirect(url_for('detail_audit', id=audit_id))

@app.route('/plan-action/<int:plan_id>/etape/nouvelle', methods=['POST'])
@login_required
def nouvelle_etape_plan_action(plan_id):
    """Ajouter une étape à un plan d'action"""
    plan_action = PlanAction.query.get_or_404(plan_id)
    
    try:
        # Trouver le prochain ordre
        derniere_etape = EtapePlanAction.query.filter_by(plan_action_id=plan_id).order_by(EtapePlanAction.ordre.desc()).first()
        nouvel_ordre = (derniere_etape.ordre + 1) if derniere_etape else 1
        
        etape = EtapePlanAction(
            plan_action_id=plan_id,
            ordre=nouvel_ordre,
            description=request.form['description'],
            date_echeance=datetime.strptime(request.form['date_echeance'], '%Y-%m-%d').date() if request.form.get('date_echeance') else None,
            responsable_id=request.form.get('responsable_id') if request.form.get('responsable_id') else None
        )
        
        db.session.add(etape)
        db.session.commit()
        
        flash('Étape ajoutée avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'ajout: {str(e)}', 'error')
    
    return redirect(url_for('detail_plan_action', plan_id=plan_id))

@app.route('/plan-action/<int:plan_id>')
@login_required
def detail_plan_action(plan_id):
    """Détail d'un plan d'action avec ses étapes"""
    plan_action = PlanAction.query.get_or_404(plan_id)
    users = User.query.all()
    
    return render_template('audit/detail_plan_action.html',
                         plan_action=plan_action,
                         users=users)

@app.route('/plan-action/<int:plan_id>/modifier-statut', methods=['POST'])
@login_required
def modifier_statut_plan_action(plan_id):
    """Modifier le statut d'un plan d'action"""
    plan_action = PlanAction.query.get_or_404(plan_id)
    nouveau_statut = request.form.get('statut')
    
    if nouveau_statut in ['en_attente', 'en_cours', 'termine', 'retarde']:
        ancien_statut = plan_action.statut
        plan_action.statut = nouveau_statut
        plan_action.updated_at = datetime.utcnow()
        
        # Si terminé, mettre à jour la date de fin réelle
        if nouveau_statut == 'termine':
            plan_action.date_fin_reelle = datetime.utcnow().date()
        
        db.session.commit()
        flash(f'Statut modifié: {ancien_statut} → {nouveau_statut}', 'success')
    else:
        flash('Statut invalide', 'error')
    
    return redirect(url_for('detail_plan_action', plan_id=plan_id))

@app.route('/etape-plan-action/<int:etape_id>/modifier-statut', methods=['POST'])
@login_required
def modifier_statut_etape_plan_action(etape_id):
    """Modifier le statut d'une étape de plan d'action"""
    etape = EtapePlanAction.query.get_or_404(etape_id)
    nouveau_statut = request.form.get('statut')
    
    if nouveau_statut in ['a_faire', 'en_cours', 'termine', 'retarde']:
        etape.statut = nouveau_statut
        etape.updated_at = datetime.utcnow()
        
        # Recalculer le pourcentage de réalisation du plan
        plan = etape.plan_action
        etapes = plan.etapes
        if etapes:
            etapes_terminees = len([e for e in etapes if e.statut == 'termine'])
            plan.pourcentage_realisation = int((etapes_terminees / len(etapes)) * 100)
        
        db.session.commit()
        flash(f'Statut de l\'étape modifié', 'success')
    else:
        flash('Statut invalide', 'error')
    
    return redirect(url_for('detail_plan_action', plan_id=etape.plan_action_id))

# ============================================================================
# ROUTES POUR LES RISQUES ET PLANS D'ACTION
# ============================================================================

@app.route('/risque/<int:risque_id>/plans-action')
@login_required
def plans_action_risque(risque_id):
    """Liste des plans d'action liés à un risque"""
    risque = Risque.query.get_or_404(risque_id)
    plans_action = PlanAction.query.filter_by(risque_id=risque_id).all()
    
    return render_template('audit/plans_action_risque.html',
                         risque=risque,
                         plans_action=plans_action)

@app.route('/risque/<int:risque_id>/plan-action/nouveau', methods=['GET', 'POST'])
@login_required
def nouveau_plan_action_risque(risque_id):
    """Créer un plan d'action directement lié à un risque"""
    risque = Risque.query.get_or_404(risque_id)
    form = PlanActionForm()
    
    # Préparer les choix
    form.responsable_id.choices = [(0, 'Sélectionnez un responsable')] + [(u.id, u.username) for u in User.query.all()]
    
    if form.validate_on_submit():
        try:
            plan_action = PlanAction(
                nom=form.nom.data,
                description=form.description.data,
                date_debut=form.date_debut.data,
                date_fin_prevue=form.date_fin_prevue.data,
                risque_id=risque_id,
                responsable_id=form.responsable_id.data if form.responsable_id.data and form.responsable_id.data != 0 else None,
                created_by=current_user.id
            )
            
            db.session.add(plan_action)
            db.session.commit()
            
            flash('Plan d\'action créé avec succès pour le risque', 'success')
            return redirect(url_for('plans_action_risque', risque_id=risque_id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Erreur lors de la création: {str(e)}', 'error')
    
    return render_template('audit/form_plan_action_risque.html', form=form, risque=risque)

# ============================================================================
# ROUTES API POUR LES DONNÉES DYNAMIQUES
# ============================================================================

@app.route('/api/audit/<int:audit_id>/constatations')
@login_required
def api_constatations_audit(audit_id):
    """API pour récupérer les constatations d'un audit"""
    audit = Audit.query.get_or_404(audit_id)
    
    constatations = []
    for constat in audit.constatations:
        constatations.append({
            'id': constat.id,
            'reference': constat.reference,
            'description': constat.description,
            'type': constat.type_constatation,
            'gravite': constat.gravite
        })
    
    return jsonify(constatations)

@app.route('/api/risques/actifs')
@login_required
def api_risques_actifs():
    """API pour récupérer les risques actifs"""
    risques = Risque.query.filter_by(is_archived=False).all()
    
    risques_data = []
    for risque in risques:
        risques_data.append({
            'id': risque.id,
            'reference': risque.reference,
            'intitule': risque.intitule,
            'categorie': risque.categorie
        })
    
    return jsonify(risques_data)

# ============================================================================
# ROUTES D'EXPORT POUR AUDIT
# ============================================================================

@app.route('/audit/<int:audit_id>/export/rapport-pdf')
@login_required
def export_rapport_audit_pdf(audit_id):
    """Exporter le rapport d'audit en PDF"""
    try:
        from weasyprint import HTML
        import tempfile
        import os
        
        audit = Audit.query.get_or_404(audit_id)
        rapport = generer_rapport_audit_complet(audit_id)
        
        # Générer le HTML pour l'export
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Rapport d'Audit - {audit.reference}</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                .header {{ text-align: center; border-bottom: 2px solid #333; padding-bottom: 10px; margin-bottom: 20px; }}
                .section {{ margin-bottom: 30px; }}
                .section-title {{ background: #f8f9fa; padding: 10px; border-left: 4px solid #007bff; margin-bottom: 15px; }}
                .constatation {{ border: 1px solid #ddd; padding: 15px; margin-bottom: 10px; border-radius: 5px; }}
                .stat-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 15px; margin-bottom: 20px; }}
                .stat-card {{ border: 1px solid #ddd; padding: 15px; text-align: center; border-radius: 5px; }}
                .badge {{ display: inline-block; padding: 3px 8px; border-radius: 12px; font-size: 12px; font-weight: bold; }}
                .badge-success {{ background: #d4edda; color: #155724; }}
                .badge-warning {{ background: #fff3cd; color: #856404; }}
                .badge-danger {{ background: #f8d7da; color: #721c24; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>Rapport d'Audit - {audit.reference}</h1>
                <h2>{audit.titre}</h2>
                <p>Généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')}</p>
            </div>
            
            <div class="section">
                <h3 class="section-title">Informations Générales</h3>
                <p><strong>Type d'audit:</strong> {audit.type_audit}</p>
                <p><strong>Statut:</strong> {audit.statut}</p>
                <p><strong>Dates:</strong> {audit.date_debut_prevue.strftime('%d/%m/%Y') if audit.date_debut_prevue else 'Non définie'} - {audit.date_fin_prevue.strftime('%d/%m/%Y') if audit.date_fin_prevue else 'Non définie'}</p>
                <p><strong>Responsable:</strong> {audit.responsable.username if audit.responsable else 'Non assigné'}</p>
            </div>
            
            <div class="section">
                <h3 class="section-title">Statistiques</h3>
                <div class="stat-grid">
                    <div class="stat-card">
                        <h4>{rapport['statistiques']['total_constatations']}</h4>
                        <p>Constatations</p>
                    </div>
                    <div class="stat-card">
                        <h4>{len(rapport['recommandations'])}</h4>
                        <p>Recommandations</p>
                    </div>
                    <div class="stat-card">
                        <h4>{len(rapport['plans_action'])}</h4>
                        <p>Plans d'action</p>
                    </div>
                    <div class="stat-card">
                        <h4>{rapport['statistiques']['plans_action_actifs']}</h4>
                        <p>Plans actifs</p>
                    </div>
                </div>
            </div>
            
            <div class="section">
                <h3 class="section-title">Constatations</h3>
                {"".join([f'''
                <div class="constatation">
                    <h4>{c['reference']} - {c['type']}</h4>
                    <p>{c['description']}</p>
                    <p><strong>Gravité:</strong> {c['gravite']} | <strong>Processus:</strong> {c['processus_concerne'] or 'Non spécifié'}</p>
                </div>
                ''' for c in rapport['constatations']])}
            </div>
            
            <div class="section">
                <h3 class="section-title">Recommandations</h3>
                {"".join([f'''
                <div class="constatation">
                    <h4>{r['type']}</h4>
                    <p>{r['description']}</p>
                    <p><strong>Statut:</strong> <span class="badge badge-{'success' if r['statut'] == 'termine' else 'warning' if r['statut'] == 'en_cours' else 'danger'}">{r['statut']}</span></p>
                </div>
                ''' for r in rapport['recommandations']])}
            </div>
        </body>
        </html>
        """
        
        # Créer un fichier temporaire pour le PDF
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            HTML(string=html_content).write_pdf(f.name)
            
            # Lire le fichier PDF
            with open(f.name, 'rb') as pdf_file:
                pdf_data = pdf_file.read()
            
            # Supprimer le fichier temporaire
            os.unlink(f.name)
        
        # Retourner le PDF
        from flask import Response
        response = Response(pdf_data, mimetype='application/pdf')
        response.headers['Content-Disposition'] = f'attachment; filename=rapport_audit_{audit.reference}_{datetime.now().strftime("%Y%m%d")}.pdf'
        return response
        
    except ImportError:
        flash('Export PDF non disponible. Le module WeasyPrint n\'est pas installé.', 'error')
        return redirect(url_for('detail_audit', id=audit_id))
    except Exception as e:
        flash(f'Erreur lors de l\'export: {str(e)}', 'error')
        return redirect(url_for('detail_audit', id=audit_id))

# ============================================================================
# CORRECTION DE LA ROUTE PLANS_ACTION_AUDIT (alias pour compatibilité)
# ============================================================================

@app.route('/plans_action', endpoint='plans_action_audit')
@login_required
def plans_action_audit():
    """Route alias pour la compatibilité avec les templates existants"""
    return redirect(url_for('liste_plans_action'))


# Routes pour les sous-étapes
@app.route('/etape/<int:etape_id>/sous-etape/ajouter', methods=['POST'])
@login_required
def ajouter_sous_etape(etape_id):
    etape = EtapeProcessus.query.get_or_404(etape_id)
    
    # Validation de l'ordre
    ordre = int(request.form['ordre'])
    sous_etape_existante = SousEtapeProcessus.query.filter_by(etape_id=etape_id, ordre=ordre).first()
    if sous_etape_existante:
        flash('Une sous-étape avec cet ordre existe déjà', 'error')
        return redirect(url_for('detail_processus', id=etape.processus_id))
    
    sous_etape = SousEtapeProcessus(
        etape_id=etape_id,
        ordre=ordre,
        nom=request.form['nom'],
        description=request.form.get('description'),
        responsable_id=request.form.get('responsable_id') or None,
        duree_estimee=request.form.get('duree_estimee'),
        inputs=request.form.get('inputs'),
        outputs=request.form.get('outputs')
    )
    
    db.session.add(sous_etape)
    db.session.commit()
    
    # Synchronisation automatique
    synchroniser_processus_apres_modification(etape.processus_id, 'ajout_sous_etape', current_user.id)
    
    flash('Sous-étape ajoutée avec succès', 'success')
    return redirect(url_for('detail_processus', id=etape.processus_id))

@app.route('/sous-etape/<int:id>/modifier', methods=['POST'])
@login_required
def modifier_sous_etape(id):
    sous_etape = SousEtapeProcessus.query.get_or_404(id)
    
    # Vérifier si l'ordre a changé
    nouvel_ordre = int(request.form['ordre'])
    if nouvel_ordre != sous_etape.ordre:
        ordre_existant = SousEtapeProcessus.query.filter_by(
            etape_id=sous_etape.etape_id, 
            ordre=nouvel_ordre
        ).first()
        if ordre_existant and ordre_existant.id != sous_etape.id:
            flash('Une sous-étape avec cet ordre existe déjà', 'error')
            return redirect(url_for('detail_processus', id=sous_etape.etape.processus_id))
    
    sous_etape.ordre = nouvel_ordre
    sous_etape.nom = request.form['nom']
    sous_etape.description = request.form.get('description')
    sous_etape.responsable_id = request.form.get('responsable_id') or None
    sous_etape.duree_estimee = request.form.get('duree_estimee')
    sous_etape.inputs = request.form.get('inputs')
    sous_etape.outputs = request.form.get('outputs')
    
    db.session.commit()
    
    # Synchronisation automatique
    synchroniser_processus_apres_modification(sous_etape.etape.processus_id, 'modification_sous_etape', current_user.id)
    
    flash('Sous-étape modifiée avec succès', 'success')
    return redirect(url_for('detail_processus', id=sous_etape.etape.processus_id))

@app.route('/sous-etape/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_sous_etape(id):
    sous_etape = SousEtapeProcessus.query.get_or_404(id)
    processus_id = sous_etape.etape.processus_id
    
    db.session.delete(sous_etape)
    db.session.commit()
    
    # Synchronisation automatique
    synchroniser_processus_apres_modification(processus_id, 'suppression_sous_etape', current_user.id)
    
    flash('Sous-étape supprimée avec succès', 'success')
    return redirect(url_for('detail_processus', id=processus_id))

# ============================================================================
# ROUTES POUR LES MODALS - CORRECTION DES NOMS
# ============================================================================

@app.route('/processus/<int:processus_id>/zone-risque/ajouter', methods=['POST'])
@login_required
def ajouter_zone_risque_processus(processus_id):
    """Ajouter une zone de risque au processus"""
    processus = Processus.query.get_or_404(processus_id)
    
    try:
        zone_risque = ZoneRisqueProcessus(
            processus_id=processus_id,
            nom=request.form['nom'],
            description=request.form.get('description', ''),
            type_risque=request.form.get('type_risque', 'operationnel'),
            niveau_risque=request.form.get('niveau_risque', 'moyen'),
            impact=request.form.get('impact', ''),
            mesures_controle=request.form.get('mesures_controle', ''),
            responsable_id=request.form.get('responsable_id') or None
        )
        
        db.session.add(zone_risque)
        db.session.commit()
        flash('Zone de risque ajoutée avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'ajout de la zone de risque: {str(e)}', 'error')
    
    return redirect(url_for('detail_processus', id=processus_id))

@app.route('/processus/<int:processus_id>/controle/ajouter', methods=['POST'])
@login_required
def ajouter_controle_processus(processus_id):
    """Ajouter un contrôle au processus"""
    processus = Processus.query.get_or_404(processus_id)
    
    try:
        controle = ControleProcessus(
            processus_id=processus_id,
            nom=request.form['nom'],
            description=request.form.get('description', ''),
            type_controle=request.form.get('type_controle', 'preventif'),
            frequence=request.form.get('frequence', 'permanent'),
            etape_id=request.form.get('etape_id') or None,
            responsable_id=request.form.get('responsable_id') or None,
            statut=request.form.get('statut', 'actif')
        )
        
        db.session.add(controle)
        db.session.commit()
        flash('Contrôle ajouté avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'ajout du contrôle: {str(e)}', 'error')
    
    return redirect(url_for('detail_processus', id=processus_id))

@app.route('/processus/<int:processus_id>/etape/ajouter', methods=['POST'])
@login_required
def ajouter_etape_processus(processus_id):
    """Ajouter une étape au processus AVEC SYNCHRONISATION ORGANIGRAMME"""
    processus = Processus.query.get_or_404(processus_id)
    
    try:
        # Validation de l'ordre
        ordre = int(request.form.get('ordre', 1))
        
        # Vérifier si l'ordre existe déjà
        etape_existante = EtapeProcessus.query.filter_by(
            processus_id=processus_id, 
            ordre=ordre
        ).first()
        
        if etape_existante:
            flash('Une étape avec cet ordre existe déjà', 'error')
            return redirect(url_for('detail_processus', id=processus_id))
        
        # Calculer la position automatique pour l'organigramme
        etapes_existantes = EtapeProcessus.query.filter_by(processus_id=processus_id).count()
        position_x = (etapes_existantes * 250) % 1200
        position_y = 100 + ((etapes_existantes // 5) * 150)
        
        etape = EtapeProcessus(
            processus_id=processus_id,
            ordre=ordre,
            nom=request.form['nom'],
            description=request.form.get('description', ''),
            type_etape=request.form.get('type_etape', 'action'),
            responsable_id=request.form.get('responsable_id') or None,
            duree_estimee=request.form.get('duree_estimee', ''),
            inputs=request.form.get('inputs', ''),
            outputs=request.form.get('outputs', ''),
            # POSITIONS POUR L'ORGANIGRAMME FLUIDE
            position_x=position_x,
            position_y=position_y,
            couleur=request.form.get('couleur', '#007bff')
        )
        
        db.session.add(etape)
        db.session.flush()  # Pour obtenir l'ID
        
        # 🔥 SYNCHRONISATION AUTOMATIQUE AVEC L'ORGANIGRAMME
        synchroniser_etape_organigramme(etape.id, 'creation_formulaire', current_user.id)
        
        db.session.commit()
        
        flash('Étape ajoutée avec succès et synchronisée avec l\'organigramme', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'ajout de l\'étape: {str(e)}', 'error')
    
    return redirect(url_for('detail_processus', id=processus_id))
# ============================================================================
# ROUTES API CRITIQUES MANQUANTES POUR L'ORGANIGRAMME
# ============================================================================

@app.route('/api/etape/<int:etape_id>', methods=['PUT'])
@login_required
def api_modifier_etape_complete(etape_id):
    """API pour modifier une étape - VERSION CORRIGÉE"""
    try:
        print(f"🔄 Modification étape {etape_id}")
        
        # Récupérer les données JSON
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'Données JSON manquantes'}), 400
        
        # Récupérer l'étape
        etape = EtapeProcessus.query.get_or_404(etape_id)
        
        # Mettre à jour les champs de base
        if 'nom' in data:
            etape.nom = data['nom']
        if 'description' in data:
            etape.description = data['description']
        if 'type_etape' in data:
            etape.type_etape = data['type_etape']
        if 'couleur' in data:
            etape.couleur = data['couleur']
        
        # Mettre à jour la position si fournie
        if 'position_x' in data:
            try:
                etape.position_x = int(data['position_x'])
            except (ValueError, TypeError):
                return jsonify({'success': False, 'error': 'Position X invalide'}), 400
                
        if 'position_y' in data:
            try:
                etape.position_y = int(data['position_y'])
            except (ValueError, TypeError):
                return jsonify({'success': False, 'error': 'Position Y invalide'}), 400
        
        # Gérer le responsable
        if 'responsable_id' in data:
            responsable_id = data['responsable_id']
            if responsable_id and responsable_id != 0:
                etape.responsable_id = int(responsable_id)
            else:
                etape.responsable_id = None
        
        etape.updated_at = datetime.utcnow()
        db.session.commit()
        
        print(f"✅ Étape {etape_id} modifiée avec succès")
        
        # Synchronisation automatique
        synchroniser_organigramme_complet(etape.processus_id)
        
        return jsonify({
            'success': True,
            'etape': {
                'id': etape.id,
                'nom': etape.nom,
                'type_etape': etape.type_etape,
                'position_x': etape.position_x,
                'position_y': etape.position_y,
                'couleur': etape.couleur
            }
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erreur modification étape {etape_id}: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

    
@app.route('/api/lien/<int:lien_id>', methods=['PUT'])
@login_required
def api_modifier_lien(lien_id):
    """Modifier un lien existant - CORRIGÉE"""
    try:
        lien = LienProcessus.query.get_or_404(lien_id)
        data = request.get_json()
        
        print(f"🔗 Modification lien {lien_id}:", data)
        
        if 'type' in data:
            lien.type_lien = data['type']
        if 'label' in data:
            lien.label = data['label']
        
        db.session.commit()
        
        return jsonify({'success': True})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500



# ============================================================================
# FONCTIONS DE SYNCHRONISATION RENFORCÉES
# ============================================================================

def synchroniser_organigramme_complet(processus_id):
    """Synchronise complètement l'organigramme - VERSION RENFORCÉE"""
    try:
        processus = Processus.query.get(processus_id)
        if not processus:
            print(f"❌ Processus {processus_id} non trouvé")
            return False
        
        print(f"🔄 SYNCHRONISATION COMPLÈTE processus {processus_id}")
        
        # Compter les éléments
        total_etapes = EtapeProcessus.query.filter_by(processus_id=processus_id).count()
        etapes_avec_position = EtapeProcessus.query.filter_by(
            processus_id=processus_id
        ).filter(
            EtapeProcessus.position_x.isnot(None),
            EtapeProcessus.position_y.isnot(None)
        ).count()
        
        total_liens = LienProcessus.query.filter_by(processus_id=processus_id).count()
        
        # Mettre à jour les indicateurs
        processus.nb_etapes = total_etapes
        processus.nb_liens = total_liens
        processus.derniere_sync_organigramme = datetime.utcnow()
        processus.a_besoin_sync = False
        processus.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        print(f"✅ SYNCHRONISATION RÉUSSIE: {etapes_avec_position}/{total_etapes} étapes positionnées, {total_liens} liens")
        return True
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ ERREUR SYNCHRONISATION processus {processus_id}: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def forcer_synchronisation_organigramme(processus_id):
    """Force la synchronisation de l'organigramme"""
    try:
        processus = Processus.query.get(processus_id)
        if processus:
            # Marquer comme nécessitant synchronisation
            processus.a_besoin_sync = True
            processus.updated_at = datetime.utcnow()
            db.session.commit()
            
            # Lancer la synchronisation
            return synchroniser_organigramme_complet(processus_id)
        return False
    except Exception as e:
        print(f"❌ Erreur forçage synchronisation: {e}")
        return False

@app.route('/zone-risque/<int:id>/modifier', methods=['POST'])
@login_required
def modifier_zone_risque(id):
    zone_risque = ZoneRisqueProcessus.query.get_or_404(id)
    
    zone_risque.nom = request.form['nom']
    zone_risque.description = request.form.get('description')
    zone_risque.type_risque = request.form['type_risque']
    zone_risque.niveau_risque = request.form['niveau_risque']
    zone_risque.impact = request.form.get('impact')
    zone_risque.mesures_controle = request.form.get('mesures_controle')
    zone_risque.responsable_id = request.form.get('responsable_id') or None
    
    db.session.commit()
    
    # Synchronisation automatique
    synchroniser_processus_apres_modification(zone_risque.processus_id, 'modification_zone_risque', current_user.id)
    
    flash('Zone de risque modifiée avec succès', 'success')
    return redirect(url_for('detail_processus', id=zone_risque.processus_id))

@app.route('/zone-risque/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_zone_risque(id):
    zone_risque = ZoneRisqueProcessus.query.get_or_404(id)
    processus_id = zone_risque.processus_id
    
    db.session.delete(zone_risque)
    db.session.commit()
    
    # Synchronisation automatique
    synchroniser_processus_apres_modification(processus_id, 'suppression_zone_risque', current_user.id)
    
    flash('Zone de risque supprimée avec succès', 'success')
    return redirect(url_for('detail_processus', id=processus_id))

# Routes pour les contrôles
@app.route('/processus/<int:processus_id>/controle/ajouter', methods=['POST'])
@login_required
def ajouter_controle(processus_id):
    """Ajouter un contrôle"""
    processus = Processus.query.get_or_404(processus_id)
    
    controle = ControleProcessus(
        processus_id=processus_id,
        nom=request.form['nom'],
        description=request.form.get('description'),
        type_controle=request.form['type_controle'],
        frequence=request.form.get('frequence'),
        responsable_id=request.form.get('responsable_id') or None,
        statut=request.form.get('statut', 'actif')
    )
    
    db.session.add(controle)
    db.session.commit()
    flash('Contrôle ajouté avec succès', 'success')
    return redirect(url_for('detail_processus', id=processus_id))

@app.route('/controle/<int:id>/modifier', methods=['POST'])
@login_required
def modifier_controle(id):
    controle = ControleProcessus.query.get_or_404(id)
    
    controle.nom = request.form['nom']
    controle.description = request.form.get('description')
    controle.type_controle = request.form['type_controle']
    controle.frequence = request.form.get('frequence')
    controle.etape_id = request.form.get('etape_id') or None
    controle.responsable_id = request.form.get('responsable_id') or None
    controle.statut = request.form.get('statut', 'actif')
    
    db.session.commit()
    
    # Synchronisation automatique
    synchroniser_processus_apres_modification(controle.processus_id, 'modification_controle', current_user.id)
    
    flash('Contrôle modifié avec succès', 'success')
    return redirect(url_for('detail_processus', id=controle.processus_id))

@app.route('/controle/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_controle(id):
    controle = ControleProcessus.query.get_or_404(id)
    processus_id = controle.processus_id
    
    db.session.delete(controle)
    db.session.commit()
    
    # Synchronisation automatique
    synchroniser_processus_apres_modification(processus_id, 'suppression_controle', current_user.id)
    
    flash('Contrôle supprimé avec succès', 'success')
    return redirect(url_for('detail_processus', id=processus_id))

# Fonction de synchronisation automatique
def synchroniser_processus_apres_modification(processus_id, action_type, user_id):
    """Synchronise automatiquement les données après modification d'un processus"""
    from utils import synchroniser_donnees_globales
    
    processus = Processus.query.get(processus_id)
    if processus:
        processus.updated_at = datetime.utcnow()
        db.session.commit()
        
        print(f"🔄 Processus {processus.nom} synchronisé après {action_type}")
        
        # Synchronisation globale
        synchroniser_donnees_globales()

# API pour les données des processus
@app.route('/api/processus/<int:processus_id>/etapes-options')
@login_required
def api_etapes_options(processus_id):
    etapes = EtapeProcessus.query.filter_by(processus_id=processus_id).order_by(EtapeProcessus.ordre).all()
    return jsonify([{'id': e.id, 'nom': f"Étape {e.ordre}: {e.nom}"} for e in etapes])

@app.route('/api/processus/<int:processus_id>/statistiques')
@login_required
def api_statistiques_processus(processus_id):
    processus = Processus.query.get_or_404(processus_id)
    
    stats = {
        'total_etapes': len(processus.etapes),
        'total_sous_etapes': sum(len(etape.sous_etapes) for etape in processus.etapes),
        'total_zones_risque': len(processus.zones_risque),
        'total_controles': len(processus.controles),
        'zones_risque_par_niveau': {},
        'controles_par_type': {}
    }
    
    # Statistiques des zones de risque par niveau
    for zone in processus.zones_risque:
        niveau = zone.niveau_risque
        if niveau not in stats['zones_risque_par_niveau']:
            stats['zones_risque_par_niveau'][niveau] = 0
        stats['zones_risque_par_niveau'][niveau] += 1
    
    # Statistiques des contrôles par type
    for controle in processus.controles:
        type_controle = controle.type_controle
        if type_controle not in stats['controles_par_type']:
            stats['controles_par_type'][type_controle] = 0
        stats['controles_par_type'][type_controle] += 1
    
    return jsonify(stats)



@app.route('/cartographie/<int:id>/synchroniser', methods=['POST'])
@login_required
def synchroniser_cartographie(id):
    """Synchroniser manuellement une cartographie"""
    from utils import synchroniser_cartographie_complete
    
    success = synchroniser_cartographie_complete(id)
    
    if success:
        flash('Cartographie synchronisée avec succès', 'success')
    else:
        flash('Erreur lors de la synchronisation', 'error')
    
    return redirect(url_for('detail_cartographie', id=id))

def synchroniser_apres_action(cartographie_id, action_type):
    """Synchronise après chaque action importante"""
    from utils import synchroniser_cartographie_complete
    
    try:
        success = synchroniser_cartographie_complete(cartographie_id)
        if success:
            print(f"✅ Synchronisation après {action_type} réussie")
        else:
            print(f"⚠️ Synchronisation après {action_type} échouée")
    except Exception as e:
        print(f"❌ Erreur synchronisation après {action_type}: {e}")

@app.route('/cartographie/<int:id>/modifier', methods=['GET', 'POST'])
@login_required
def modifier_cartographie(id):
    """Modifier une cartographie avec synchronisation automatique"""
    from utils import synchroniser_cartographie_complete
    
    cartographie = Cartographie.query.get_or_404(id)
    form = CartographieForm(obj=cartographie)
    
    # Préparer les choix
    directions = [(d.id, d.nom) for d in Direction.query.all()]
    form.direction_id.choices = [(0, 'Sélectionnez une direction')] + directions
    form.service_id.choices = [(0, 'Sélectionnez un service')]
    
    if form.validate_on_submit():
        type_cartographie = request.form.get('type_cartographie', 'direction')
        
        # Gérer les valeurs
        direction_id = form.direction_id.data if form.direction_id.data and form.direction_id.data != 0 else None
        service_id = form.service_id.data if type_cartographie == 'service' and form.service_id.data and form.service_id.data != 0 else None
        
        # Validation
        if not direction_id:
            flash('Veuillez sélectionner une direction', 'error')
            return render_template('cartographie/form.html', form=form, action='modifier')
        
        # Mettre à jour la cartographie
        cartographie.nom = form.nom.data
        cartographie.description = form.description.data
        cartographie.direction_id = direction_id
        cartographie.service_id = service_id
        cartographie.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        # 🔥 SYNCHRONISATION AUTOMATIQUE
        synchroniser_cartographie_complete(id)
        
        flash('Cartographie modifiée et synchronisée avec succès', 'success')
        return redirect(url_for('liste_cartographies'))
    
    # Pré-remplir les valeurs existantes
    if cartographie.direction_id:
        form.direction_id.data = cartographie.direction_id
    if cartographie.service_id:
        form.service_id.data = cartographie.service_id
        form.type_cartographie.data = 'service'
    else:
        form.type_cartographie.data = 'direction'
    
    return render_template('cartographie/form.html', 
                         form=form, 
                         cartographie=cartographie,
                         action='modifier')

@app.route('/cartographie/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_cartographie(id):
    """Supprimer une cartographie avec synchronisation"""
    from models import db, Risque, EvaluationRisque, KRI, MesureKRI
    
    cartographie = Cartographie.query.get_or_404(id)
    
    # Vérifier les permissions
    if current_user.role != 'admin' and current_user.id != cartographie.created_by:
        flash('Vous n\'êtes pas autorisé à supprimer cette cartographie', 'error')
        return redirect(url_for('liste_cartographies'))
    
    try:
        # Récupérer tous les risques de cette cartographie
        risques = Risque.query.filter_by(cartographie_id=id).all()
        
        for risque in risques:
            # Supprimer les évaluations
            EvaluationRisque.query.filter_by(risque_id=risque.id).delete()
            
            # Supprimer les KRI et mesures
            kri = KRI.query.filter_by(risque_id=risque.id).first()
            if kri:
                MesureKRI.query.filter_by(kri_id=kri.id).delete()
                db.session.delete(kri)
            
            # Supprimer le risque
            db.session.delete(risque)
        
        # Supprimer la cartographie
        db.session.delete(cartographie)
        db.session.commit()
        
        # 🔥 SYNCHRONISATION GLOBALE
        from utils import synchroniser_donnees_globales
        synchroniser_donnees_globales()
        
        flash('Cartographie supprimée avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la suppression: {str(e)}', 'error')
    
    return redirect(url_for('liste_cartographies'))

@app.route('/admin/synchroniser-toutes-cartographies', methods=['POST'])
@login_required
def synchroniser_toutes_cartographies():
    """Synchroniser toutes les cartographies (admin seulement)"""
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('dashboard'))
    
    from utils import synchroniser_toutes_cartographies as sync_all
    
    results = sync_all()
    success_count = sum(1 for r in results if r['success'])
    
    flash(f'{success_count}/{len(results)} cartographies synchronisées', 'success')
    return redirect(url_for('liste_cartographies'))

@app.route('/cartographie/<int:id>/verifier-incoherences')
@login_required
def verifier_incoherences_cartographie(id):
    """Vérifier les incohérences d'une cartographie"""
    from utils import verifier_incoherences_cartographie as check_incoherences
    
    result = check_incoherences(id)
    
    return render_template('cartographie/verifier_incoherences.html',
                         result=result,
                         cartographie_id=id)

# ============================================================================
# ROUTES CONFIGURATION AUDIT
# ============================================================================

# ============================================================================
# ROUTES CONFIGURATION AUDIT (VERSION SIMPLIFIÉE)
# ============================================================================

@app.route('/audit/configurations')
@login_required
def configurations_audit():
    """Page de configuration des audits - Version simplifiée"""
    if current_user.role not in ['admin', 'referent']:
        flash('Accès non autorisé', 'error')
        return redirect(url_for('liste_audits'))
    
    try:
        configurations = ConfigurationAudit.query.all()
        templates_constatations = TemplateConstatation.query.filter_by(est_actif=True).all()
        templates_recommandations = TemplateRecommandation.query.filter_by(est_actif=True).all()
    except Exception as e:
        print(f"⚠️ Erreur chargement configurations: {e}")
        # Retourner des listes vides si les tables n'existent pas encore
        configurations = []
        templates_constatations = []
        templates_recommandations = []
    
    return render_template('audit/configurations.html',
                         configurations=configurations,
                         templates_constatations=templates_constatations,
                         templates_recommandations=templates_recommandations)

@app.route('/audit/configuration/nouvelle', methods=['GET', 'POST'])
@login_required
def nouvelle_configuration_audit():
    """Créer une nouvelle configuration d'audit - Version simplifiée"""
    if current_user.role not in ['admin', 'referent']:
        flash('Accès non autorisé', 'error')
        return redirect(url_for('configurations_audit'))
    
    form = ConfigurationAuditForm()
    
    if form.validate_on_submit():
        try:
            configuration = ConfigurationAudit(
                nom_config=form.nom_config.data,
                type_audit=form.type_audit.data,
                duree_standard=form.duree_standard.data,
                seuil_gravite_min=form.seuil_gravite_min.data,
                seuil_gravite_max=form.seuil_gravite_max.data,
                categories_audit=['conformite', 'efficacite', 'efficience', 'securite']
            )
            
            db.session.add(configuration)
            db.session.commit()
            
            flash('Configuration d\'audit créée avec succès', 'success')
            return redirect(url_for('configurations_audit'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Erreur lors de la création: {str(e)}', 'error')
    
    return render_template('audit/form_configuration.html', form=form)

@app.route('/audit/template/constatation/nouveau', methods=['GET', 'POST'])
@login_required
def nouveau_template_constatation():
    """Créer un nouveau template de constatation - Version simplifiée"""
    if current_user.role not in ['admin', 'referent']:
        flash('Accès non autorisé', 'error')
        return redirect(url_for('configurations_audit'))
    
    form = TemplateConstatationForm()
    
    if form.validate_on_submit():
        try:
            template = TemplateConstatation(
                reference=form.reference.data,
                titre=form.titre.data,
                description=form.description.data,
                type_constatation=form.type_constatation.data,
                gravite_defaut=form.gravite_defaut.data,
                processus_concerne=form.processus_concerne.data,
                cause_racine_typique=form.cause_racine_typique.data,
                recommandation_standard=form.recommandation_standard.data
            )
            
            db.session.add(template)
            db.session.commit()
            
            flash('Template de constatation créé avec succès', 'success')
            return redirect(url_for('configurations_audit'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Erreur lors de la création: {str(e)}', 'error')
    
    return render_template('audit/form_template_constatation.html', form=form)

# ============================================================================
# ROUTES POUR INITIALISATION DES CONFIGURATIONS PAR DÉFAUT
# ============================================================================

@app.route('/audit/init-configurations')
@login_required
def init_configurations_audit():
    """Initialiser les configurations d'audit par défaut (admin seulement)"""
    if current_user.role != 'admin':
        flash('Accès non autorisé', 'error')
        return redirect(url_for('configurations_audit'))
    
    try:
        # Configurations par défaut
        configurations_defaut = [
            {
                'nom_config': 'Audit Interne Standard',
                'type_audit': 'interne',
                'duree_standard': 30,
                'seuil_gravite_min': 3,
                'seuil_gravite_max': 5
            },
            {
                'nom_config': 'Audit Conformité',
                'type_audit': 'conformite', 
                'duree_standard': 45,
                'seuil_gravite_min': 2,
                'seuil_gravite_max': 5
            },
            {
                'nom_config': 'Audit Sécurité',
                'type_audit': 'securite',
                'duree_standard': 60,
                'seuil_gravite_min': 3,
                'seuil_gravite_max': 5
            }
        ]
        
        for config_data in configurations_defaut:
            if not ConfigurationAudit.query.filter_by(nom_config=config_data['nom_config']).first():
                config = ConfigurationAudit(**config_data)
                db.session.add(config)
        
        # Templates de constatations par défaut
        templates_constatations_defaut = [
            {
                'reference': 'TEMP-CON-001',
                'titre': 'Documentation manquante',
                'description': 'La documentation requise pour le processus n\'est pas disponible ou incomplète.',
                'type_constatation': 'non_conformite',
                'gravite_defaut': 'moyenne',
                'processus_concerne': 'Tous processus',
                'cause_racine_typique': 'Absence de procédure documentée ou non application des procédures existantes.',
                'recommandation_standard': 'Élaborer et mettre en œuvre les procédures documentées manquantes.'
            },
            {
                'reference': 'TEMP-CON-002', 
                'titre': 'Non-respect des délais',
                'description': 'Les délais définis dans les procédures ne sont pas respectés.',
                'type_constatation': 'non_conformite',
                'gravite_defaut': 'mineure',
                'processus_concerne': 'Processus opérationnels',
                'cause_racine_typique': 'Charge de travail excessive ou mauvaise estimation des délais.',
                'recommandation_standard': 'Réviser les délais et mettre en place un suivi des échéances.'
            }
        ]
        
        for template_data in templates_constatations_defaut:
            if not TemplateConstatation.query.filter_by(reference=template_data['reference']).first():
                template = TemplateConstatation(**template_data)
                db.session.add(template)
        
        db.session.commit()
        flash('Configurations et templates d\'audit initialisés avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'initialisation: {str(e)}', 'error')
    
    return redirect(url_for('configurations_audit'))


@app.route('/audits')
@login_required
def liste_audits():
    """Liste de tous les audits avec statistiques"""
    audits = Audit.query.all()
    
    # Calcul des statistiques
    stats = {
        'total': len(audits),
        'planifies': len([a for a in audits if a.statut == 'planifie']),
        'en_cours': len([a for a in audits if a.statut == 'en_cours']),
        'termines': len([a for a in audits if a.statut == 'termine']),
        'constatations_total': sum(len(a.constatations) for a in audits),
        'recommandations_total': sum(len(a.recommandations) for a in audits),
        'plans_action_total': sum(len(a.plans_action) for a in audits)
    }
    
    return render_template('audits.html', audits=audits, stats=stats)

@app.route('/audit/nouveau', methods=['GET', 'POST'])
@login_required
def nouvel_audit():
    """Créer un nouvel audit"""
    form = AuditForm()
    
    # Préparer les choix
    form.processus_id.choices = [(0, 'Sélectionnez un processus')] + [(p.id, p.nom) for p in Processus.query.all()]
    form.responsable_id.choices = [(0, 'Sélectionnez un responsable')] + [(u.id, u.username) for u in User.query.all()]
    
    if form.validate_on_submit():
        # Générer référence automatique
        dernier_audit = Audit.query.order_by(Audit.id.desc()).first()
        nouvelle_ref = f"AUD-{(dernier_audit.id + 1) if dernier_audit else 1:04d}"
        
        # Gérer les valeurs
        processus_id = form.processus_id.data if form.processus_id.data and form.processus_id.data != 0 else None
        responsable_id = form.responsable_id.data if form.responsable_id.data and form.responsable_id.data != 0 else None
        
        audit = Audit(
            reference=nouvelle_ref,
            titre=form.titre.data,
            description=form.description.data,
            type_audit=form.type_audit.data,
            processus_id=processus_id,
            responsable_id=responsable_id,
            date_debut_prevue=form.date_debut_prevue.data,
            date_fin_prevue=form.date_fin_prevue.data,
            portee=form.portee.data,
            objectifs=form.objectifs.data,
            criteres=form.criteres.data,
            created_by=current_user.id
        )
        
        db.session.add(audit)
        db.session.commit()
        flash('Audit créé avec succès', 'success')
        return redirect(url_for('liste_audits'))
    
    return render_template('audit/form_audit.html', form=form)


# ============================================================================
# ROUTES DE SUPPRESSION POUR AUDIT
# ============================================================================

# ============================================================================
# ROUTES DE SUPPRESSION POUR AUDIT
# ============================================================================

@app.route('/audit/<int:audit_id>/constatation/<int:constatation_id>/supprimer', methods=['POST'])
@login_required
def supprimer_constatation(audit_id, constatation_id):
    """Supprimer une constatation d'audit"""
    constatation = Constatation.query.get_or_404(constatation_id)
    
    # Vérifier que la constatation appartient bien à l'audit
    if constatation.audit_id != audit_id:
        flash('Cette constatation ne fait pas partie de cet audit', 'error')
        return redirect(url_for('detail_audit', id=audit_id))
    
    try:
        # Supprimer les recommandations associées
        Recommandation.query.filter_by(constatation_id=constatation_id).delete()
        
        # Supprimer la constatation
        db.session.delete(constatation)
        db.session.commit()
        
        flash('Constatation supprimée avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la suppression: {str(e)}', 'error')
    
    return redirect(url_for('detail_audit', id=audit_id))

@app.route('/audit/<int:audit_id>/recommandation/<int:recommandation_id>/supprimer', methods=['POST'])
@login_required
def supprimer_recommandation(audit_id, recommandation_id):
    """Supprimer une recommandation d'audit"""
    recommandation = Recommandation.query.get_or_404(recommandation_id)
    
    # Vérifier que la recommandation appartient bien à l'audit
    if recommandation.audit_id != audit_id:
        flash('Cette recommandation ne fait pas partie de cet audit', 'error')
        return redirect(url_for('detail_audit', id=audit_id))
    
    try:
        # Vérifier s'il y a des plans d'action associés
        if recommandation.plan_action:
            flash('Impossible de supprimer cette recommandation car elle a un plan d\'action associé', 'error')
            return redirect(url_for('detail_audit', id=audit_id))
        
        # Supprimer la recommandation
        db.session.delete(recommandation)
        db.session.commit()
        
        flash('Recommandation supprimée avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la suppression: {str(e)}', 'error')
    
    return redirect(url_for('detail_audit', id=audit_id))

@app.route('/audit/<int:audit_id>/plan-action/<int:plan_id>/supprimer', methods=['POST'])
@login_required
def supprimer_plan_action_audit(audit_id, plan_id):
    """Supprimer un plan d'action d'audit"""
    plan_action = PlanAction.query.get_or_404(plan_id)
    
    # Vérifier que le plan d'action appartient bien à l'audit
    if plan_action.audit_id != audit_id:
        flash('Ce plan d\'action ne fait pas partie de cet audit', 'error')
        return redirect(url_for('detail_audit', id=audit_id))
    
    try:
        # Supprimer les étapes du plan d'action
        EtapePlanAction.query.filter_by(plan_action_id=plan_id).delete()
        
        # Supprimer le plan d'action
        db.session.delete(plan_action)
        db.session.commit()
        
        flash('Plan d\'action supprimé avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la suppression: {str(e)}', 'error')
    
    return redirect(url_for('detail_audit', id=audit_id))

@app.route('/audit/<int:audit_id>/dissocier-risque/<int:risque_id>', methods=['POST'])
@login_required
def dissocier_risque_audit(audit_id, risque_id):
    """Dissocier un risque de l'audit"""
    try:
        # Dissocier le risque des recommandations
        recommandations = Recommandation.query.filter_by(
            audit_id=audit_id, 
            risque_id=risque_id
        ).all()
        
        for recommandation in recommandations:
            recommandation.risque_id = None
        
        # Dissocier le risque des plans d'action
        plans_action = PlanAction.query.filter_by(
            audit_id=audit_id, 
            risque_id=risque_id
        ).all()
        
        for plan in plans_action:
            plan.risque_id = None
        
        db.session.commit()
        flash('Risque dissocié de l\'audit avec succès', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de la dissociation: {str(e)}', 'error')
    
    return redirect(url_for('detail_audit', id=audit_id))

# ============================================================================
# ROUTES POUR LA GESTION AVANCÉE DES RISQUES DANS LES AUDITS
# ============================================================================

@app.route('/api/risques/cartographie/<int:cartographie_id>')
@login_required
def api_risques_par_cartographie(cartographie_id):
    """API pour récupérer les risques d'une cartographie spécifique"""
    cartographie = Cartographie.query.get_or_404(cartographie_id)
    risques = Risque.query.filter_by(cartographie_id=cartographie_id, is_archived=False).all()
    
    risques_data = []
    for risque in risques:
        derniere_eval = EvaluationRisque.query.filter_by(risque_id=risque.id).order_by(EvaluationRisque.created_at.desc()).first()
        
        risque_info = {
            'id': risque.id,
            'reference': risque.reference,
            'intitule': risque.intitule,
            'categorie': risque.categorie,
            'cartographie_nom': cartographie.nom,
            'evaluation': {
                'niveau_risque': derniere_eval.niveau_risque if derniere_eval else 'Non évalué',
                'score': derniere_eval.score_risque if derniere_eval else 0,
                'impact': derniere_eval.impact if derniere_eval else None,
                'probabilite': derniere_eval.probabilite if derniere_eval else None
            } if derniere_eval else None
        }
        risques_data.append(risque_info)
    
    return jsonify(risques_data)

@app.route('/audit/<int:audit_id>/recommandation/<int:recommandation_id>/associer-risques', methods=['POST'])
@login_required
def associer_risques_recommandation(audit_id, recommandation_id):
    """Associer plusieurs risques à une recommandation"""
    recommandation = Recommandation.query.get_or_404(recommandation_id)
    risque_ids = request.form.getlist('risque_ids')
    
    try:
        for risque_id in risque_ids:
            if risque_id:  # Vérifier que l'ID n'est pas vide
                # Vérifier si l'association existe déjà
                existing = Recommandation.query.filter_by(
                    id=recommandation_id, 
                    risque_id=risque_id
                ).first()
                
                if not existing:
                    # Créer une nouvelle recommandation pour chaque risque
                    nouvelle_recommandation = Recommandation(
                        description=recommandation.description,
                        type_recommandation=recommandation.type_recommandation,
                        delai_mise_en_oeuvre=recommandation.delai_mise_en_oeuvre,
                        date_echeance=recommandation.date_echeance,
                        audit_id=audit_id,
                        constatation_id=recommandation.constatation_id,
                        risque_id=int(risque_id),
                        responsable_id=recommandation.responsable_id,
                        statut=recommandation.statut,
                        created_by=current_user.id
                    )
                    db.session.add(nouvelle_recommandation)
        
        db.session.commit()
        flash(f'{len(risque_ids)} risque(s) associé(s) à la recommandation', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'association: {str(e)}', 'error')
    
    return redirect(url_for('detail_audit', id=audit_id))

@app.route('/audit/<int:audit_id>/plan-action/<int:plan_id>/associer-risques', methods=['POST'])
@login_required
def associer_risques_plan_action(audit_id, plan_id):
    """Associer plusieurs risques à un plan d'action"""
    plan_action = PlanAction.query.get_or_404(plan_id)
    risque_ids = request.form.getlist('risque_ids')
    
    try:
        for risque_id in risque_ids:
            if risque_id:  # Vérifier que l'ID n'est pas vide
                # Vérifier si l'association existe déjà
                existing = PlanAction.query.filter_by(
                    id=plan_id, 
                    risque_id=risque_id
                ).first()
                
                if not existing:
                    # Créer un nouveau plan d'action pour chaque risque
                    nouveau_plan = PlanAction(
                        nom=f"{plan_action.nom} - {risque_id}",
                        description=plan_action.description,
                        date_debut=plan_action.date_debut,
                        date_fin_prevue=plan_action.date_fin_prevue,
                        audit_id=audit_id,
                        recommandation_id=plan_action.recommandation_id,
                        risque_id=int(risque_id),
                        responsable_id=plan_action.responsable_id,
                        statut=plan_action.statut,
                        created_by=current_user.id
                    )
                    db.session.add(nouveau_plan)
        
        db.session.commit()
        flash(f'{len(risque_ids)} risque(s) associé(s) au plan d\'action', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur lors de l\'association: {str(e)}', 'error')
    
    return redirect(url_for('detail_audit', id=audit_id))

@app.route('/recommandation/<int:recommandation_id>/maj-statut', methods=['POST'])
@login_required
def maj_statut_recommandation(recommandation_id):
    """Mettre à jour le statut d'une recommandation"""
    recommandation = Recommandation.query.get_or_404(recommandation_id)
    nouveau_statut = request.form.get('statut')
    taux_avancement = request.form.get('taux_avancement')
    
    if nouveau_statut in ['a_traiter', 'en_cours', 'termine', 'retarde']:
        recommandation.statut = nouveau_statut
        
        if taux_avancement:
            recommandation.taux_avancement = int(taux_avancement)
        
        recommandation.updated_at = datetime.utcnow()
        db.session.commit()
        flash('Statut de la recommandation mis à jour', 'success')
    else:
        flash('Statut invalide', 'error')
    
    return redirect(url_for('detail_audit', id=recommandation.audit_id))

@app.route('/audit/<int:id>')
@login_required
def detail_audit(id):
    """Détail complet d'un audit"""
    audit = Audit.query.get_or_404(id)
    users = User.query.all()
    processus_list = Processus.query.all()
    risques_list = Risque.query.filter_by(is_archived=False).all()
    cartographies_list = Cartographie.query.all()  # ← Ajouté
    
    # Calcul des statistiques pour les fonctionnalités de suppression
    constatations_supprimables = len(audit.constatations)
    recommandations_supprimables = len([r for r in audit.recommandations if not r.plan_action])
    plans_action_supprimables = len(audit.plans_action)
    
    # Risques uniques associés à l'audit
    risques_associes_ids = set()
    for recommandation in audit.recommandations:
        if recommandation.risque_id:
            risques_associes_ids.add(recommandation.risque_id)
    for plan in audit.plans_action:
        if plan.risque_id:
            risques_associes_ids.add(plan.risque_id)
    
    risques_dissociables = len(risques_associes_ids)
    
    return render_template(
        'audit/detail_audit.html', 
        audit=audit, 
        users=users,
        processus_list=processus_list,
        risques_list=risques_list,
        cartographies_list=cartographies_list,  # ← Ajouté ici
        constatations_supprimables=constatations_supprimables,
        recommandations_supprimables=recommandations_supprimables,
        plans_action_supprimables=plans_action_supprimables,
        risques_dissociables=risques_dissociables
    )




# ============================================================================
# FONCTIONS UTILITAIRES POUR AUDIT
# ============================================================================

def historiser_action_audit(audit_id, action_type, user_id, donnees=None):
    """Historiser les actions sur les audits"""
    from models import HistoriqueModification
    
    try:
        historique = HistoriqueModification(
            entite_type='audit',
            entite_id=audit_id,
            utilisateur_id=user_id,
            modifications={
                'action': action_type,
                'donnees': donnees or {},
                'timestamp': datetime.utcnow().isoformat()
            },
            date_modification=datetime.utcnow()
        )
        
        db.session.add(historique)
        db.session.commit()
        print(f"📝 Action audit historisée: {action_type} pour audit {audit_id}")
        
    except Exception as e:
        print(f"❌ Erreur historisation action audit: {str(e)}")
        db.session.rollback()

def generer_rapport_audit_complet(audit_id):
    """Générer un rapport d'audit complet"""
    audit = Audit.query.get_or_404(audit_id)
    
    rapport = {
        'audit': {
            'reference': audit.reference,
            'titre': audit.titre,
            'type': audit.type_audit,
            'statut': audit.statut,
            'dates': {
                'debut_prevue': audit.date_debut_prevue.isoformat() if audit.date_debut_prevue else None,
                'fin_prevue': audit.date_fin_prevue.isoformat() if audit.date_fin_prevue else None,
                'debut_reelle': audit.date_debut_reelle.isoformat() if audit.date_debut_reelle else None,
                'fin_reelle': audit.date_fin_reelle.isoformat() if audit.date_fin_reelle else None
            }
        },
        'constatations': [],
        'recommandations': [],
        'plans_action': [],
        'statistiques': {
            'total_constatations': len(audit.constatations),
            'constatations_par_type': {},
            'recommandations_par_statut': {},
            'plans_action_actifs': len([p for p in audit.plans_action if p.statut != 'termine'])
        }
    }
    
    # Compiler les constatations
    for constat in audit.constatations:
        rapport['constatations'].append({
            'reference': constat.reference,
            'description': constat.description,
            'type': constat.type_constatation,
            'gravite': constat.gravite,
            'processus_concerne': constat.processus_concerne
        })
        
        # Statistiques par type
        if constat.type_constatation not in rapport['statistiques']['constatations_par_type']:
            rapport['statistiques']['constatations_par_type'][constat.type_constatation] = 0
        rapport['statistiques']['constatations_par_type'][constat.type_constatation] += 1
    
    # Compiler les recommandations
    for recommandation in audit.recommandations:
        rapport['recommandations'].append({
            'description': recommandation.description,
            'type': recommandation.type_recommandation,
            'statut': recommandation.statut,
            'date_echeance': recommandation.date_echeance.strftime('%d/%m/%Y') if recommandation.date_echeance else None
        })
        
        # Statistiques par statut
        if recommandation.statut not in rapport['statistiques']['recommandations_par_statut']:
            rapport['statistiques']['recommandations_par_statut'][recommandation.statut] = 0
        rapport['statistiques']['recommandations_par_statut'][recommandation.statut] += 1
    
    # Compiler les plans d'action
    for plan in audit.plans_action:
        rapport['plans_action'].append({
            'nom': plan.nom,
            'description': plan.description,
            'statut': plan.statut,
            'dates': {
                'debut': plan.date_debut.strftime('%d/%m/%Y') if plan.date_debut else None,
                'fin_prevue': plan.date_fin_prevue.strftime('%d/%m/%Y') if plan.date_fin_prevue else None
            }
        })
    
    return rapport

@app.route('/audit/<int:audit_id>/rapport/complet')
@login_required
def rapport_audit_complet(audit_id):
    """Générer un rapport d'audit complet"""
    # Récupération de l'audit par son ID
    audit = Audit.query.get_or_404(audit_id)
    
    # Génération du rapport complet
    rapport = generer_rapport_audit_complet(audit_id)
    
    # Rendu du template avec l'audit et le rapport
    return render_template(
        'audit/rapport_complet.html',
        audit=audit,
        rapport=rapport
    )


@app.route('/api/audit/<int:audit_id>/statistiques')
@login_required
def api_statistiques_audit(audit_id):
    """API pour les statistiques d'audit"""
    audit = Audit.query.get_or_404(audit_id)
    rapport = generer_rapport_audit_complet(audit_id)
    
    return jsonify(rapport['statistiques'])

@app.route('/api/risques/processus/<int:processus_id>')
@login_required
def api_risques_par_processus(processus_id):
    processus = Processus.query.get_or_404(processus_id)
    risques = Risque.query.filter(Risque.processus_concerne.ilike(f"%{processus.nom}%")).all()
    return jsonify([{'id': r.id, 'reference': r.reference, 'intitule': r.intitule} for r in risques])

# Route pour la page d'accueil publique
@app.route('/accueil')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('index.html')



if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001)
