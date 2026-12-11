"""Seed de demostración 100% ficticio e idempotente (fases 1 y 2).

Crea el despacho demo con un usuario por rol y expedientes ficticios en
varios estados procesales. La contraseña demo es solo para local y está
documentada en README.md / docs/SESIONES.md; nunca usar con datos
reales. Ejecutar: python -m firm.seed  (desde backend-api/)
"""
import os

from . import privacy, store
from .security import hash_password

DEMO_PASSWORD = "demo1234"
DEMO_USERS = [
    ("abogado@demo.lawlab", "Lucía Ferrer (demo)", "abogado"),
    ("equipo@demo.lawlab", "Marcos Ruiz (demo)", "equipo"),
    ("admin@demo.lawlab", "Carmen Sanz (demo)", "administracion"),
    ("cliente@demo.lawlab", "Ana Beltrán (demo)", "cliente"),
]


def seed_demo(conn=None) -> dict:
    own = conn is None
    conn = conn or store.connect()
    try:
        firm = store.get_firm_by_slug(conn, "demo")
        if firm:
            seed_phase2(conn, firm); seed_phase4(conn, firm); seed_phase5(conn, firm)
            _seed_privacy(conn, firm)
            return {"firm": firm, "created": False}
        firm = store.create_firm(conn, "demo", "Despacho Demo Laboral")
        fid = firm["id"]

        clients = [
            store.create_party(conn, fid, "cliente", "Ana Beltrán (ficticia)",
                               "ana@ejemplo.invalid", "", "Cliente de demostración."),
            store.create_party(conn, fid, "cliente", "Jorge Paredes (ficticio)"),
            store.create_party(conn, fid, "cliente", "Marta Ibáñez (ficticia)"),
        ]
        opposing = [
            store.create_party(conn, fid, "contraria", "Logística Sur S.L. (ficticia)"),
            store.create_party(conn, fid, "contraria", "Hostelería Vega S.A. (ficticia)"),
            store.create_party(conn, fid, "contraria", "Talleres Ronda S.L. (ficticia)"),
        ]
        users = {}
        for email, name, role in DEMO_USERS:
            party_id = clients[0]["id"] if role == "cliente" else None
            users[role] = store.create_user(
                conn, fid, email, name, role, hash_password(DEMO_PASSWORD), party_id)

        specs = [
            ("Despido disciplinario — Ana Beltrán", "despido", "revision", 0, 0,
             "Carta de despido recibida; pendiente revisión del abogado."),
            ("Reclamación de cantidad — Jorge Paredes", "cantidad", "estudio", 1, 1,
             "Nóminas por revisar; horas extra sin abonar."),
            ("Despido objetivo — Marta Ibáñez", "despido", "conciliacion", 2, 2,
             "Papeleta presentada; esperando fecha de conciliación."),
            ("Consulta inicial — Ana Beltrán", "otro", "intake", 0, 1,
             "Primera llamada registrada; falta documentación."),
            ("Demanda por despido — Jorge Paredes", "despido", "demanda", 1, 0,
             "Demanda redactada en borrador para revisión y firma."),
            ("Acuerdo cerrado — Marta Ibáñez", "cantidad", "cerrado", 2, 1,
             "Acuerdo en conciliación; expediente archivado."),
        ]
        for title, mtype, status, ci, oi, summary in specs:
            matter = store.create_matter(
                conn, fid, title, mtype, status,
                client_party_id=clients[ci]["id"],
                opposing_party_id=opposing[oi]["id"],
                responsible_user_id=users["abogado"]["id"],
                summary=summary,
                team_user_ids=[users["equipo"]["id"]],
            )
            store.add_activity(conn, fid, matter["id"], users["equipo"]["id"],
                               "intake", "Expediente creado (demo)",
                               "Alta ficticia para demostración de la fase 1.")
            store.create_document(
                conn, fid, matter["id"], users["equipo"]["id"],
                "Documento inicial (demo)", "otro", "demo.txt",
                "Contenido ficticio de demostración. Sin datos reales.")
        store.audit(conn, fid, users["abogado"]["id"], "seed", "firm", fid,
                    "Seed demo ficticio creado")
        conn.commit()
        seed_phase2(conn, firm); seed_phase4(conn, firm); seed_phase5(conn, firm)
        _seed_privacy(conn, firm)
        return {"firm": firm, "created": True}
    finally:
        if own:
            conn.close()




def _business_days_ago(n: int):
    """Fecha de hace n días hábiles (para que el semáforo demo se vea hoy)."""
    from datetime import date, timedelta

    from . import deadlines

    day, counted = date.today(), 0
    holidays = {date.fromisoformat(h["date"]) for h in deadlines.SEED_HOLIDAYS}
    while counted < n:
        day -= timedelta(days=1)
        if day.weekday() < 5 and day not in holidays:
            counted += 1
    return day


def seed_phase2(conn, firm) -> dict:
    """Plazos/tareas/revisión demo ficticios, fechas relativas a hoy.

    Idempotente: si el despacho ya tiene tareas, no toca nada. Sirve también
    para actualizar la demo de fase 1 ya creada.
    """
    from datetime import date, timedelta

    fid = firm["id"]
    store.ensure_seed_holidays(conn, fid)
    if store.list_tasks(conn, fid):
        conn.commit()
        return {"created": False}
    users = {u["role"]: u for u in store.list_users(conn, fid)}
    matters = {m["status"]: m for m in store.list_matters(conn, fid)}
    equipo, abogado = users["equipo"]["id"], users["abogado"]["id"]
    today = date.today()

    # Revisión (Ana, despido): quedan ~3 días hábiles, checklist a medias,
    # esperando revisión del abogado.
    m = matters.get("revision")
    if m:
        store.upsert_dismissal_deadline(conn, fid, m["id"], equipo,
                                        _business_days_ago(17))
        created = store.apply_dismissal_checklist(conn, fid, m["id"], equipo, equipo)
        for task in created[:3]:
            store.update_task(conn, fid, task["id"], equipo, status="hecha")
        store.create_review(conn, fid, m["id"], equipo,
                            "Triaje y checklist preparados (demo). Revisar plazo: "
                            "quedan pocos días hábiles.")
    # Conciliación (Marta): papeleta presentada, plazo suspendido.
    m = matters.get("conciliacion")
    if m:
        store.upsert_dismissal_deadline(
            conn, fid, m["id"], equipo, _business_days_ago(28),
            papeleta_date=_business_days_ago(12))
        store.create_task(conn, fid, m["id"], equipo,
                          "Confirmar fecha del acto de conciliación (demo)",
                          assignee_user_id=equipo, due_date=today + timedelta(days=2))
    # Demanda (Jorge): acto celebrado, plazo reanudado y crítico.
    m = matters.get("demanda")
    if m:
        store.upsert_dismissal_deadline(
            conn, fid, m["id"], abogado, _business_days_ago(35),
            papeleta_date=_business_days_ago(30),
            conciliation_date=_business_days_ago(15))
        store.create_task(conn, fid, m["id"], equipo,
                          "Cerrar documental numerada para la demanda (demo)",
                          assignee_user_id=equipo, due_date=today + timedelta(days=1))
    # Entrada/estudio: tareas sueltas del equipo y administración.
    m = matters.get("intake")
    if m:
        store.create_task(conn, fid, m["id"], equipo,
                          "Pedir carta de despido y nóminas al cliente (demo)",
                          assignee_user_id=equipo, due_date=today)
    m = matters.get("estudio")
    if m:
        store.create_task(conn, fid, m["id"], equipo,
                          "Revisar nóminas y horas extra (demo)",
                          assignee_user_id=equipo,
                          due_date=today + timedelta(days=3))
    store.audit(conn, fid, abogado, "seed", "firm", fid,
                "Seed fase 2 demo: plazos, tareas y cola de revisión")
    conn.commit()
    return {"created": True}

def seed_phase4(conn, firm) -> dict:
    """Portal/comunicaciones demo ficticios. Idempotente por mensajes."""
    fid = firm["id"]
    if conn.execute("SELECT COUNT(*) c FROM messages WHERE firm_id=?",
                    (fid,)).fetchone()["c"]:
        return {"created": False}
    users = {u["role"]: u for u in store.list_users(conn, fid)}
    matters = store.list_matters(conn, fid, users["cliente"]["party_id"])
    if not matters:
        return {"created": False}
    matter = matters[0]
    equipo = store.get_user(conn, users["equipo"]["id"])
    store.create_document_request(conn, fid, matter["id"], equipo["id"],
                                  "Últimas 3 nóminas (demo)")
    store.create_message(
        conn, fid, matter["id"], equipo,
        store.MESSAGE_TEMPLATES["peticion_documentos"].format(
            document="Últimas 3 nóminas (demo)"),
        template_key="peticion_documentos")
    store.audit(conn, fid, equipo["id"], "seed", "firm", fid,
                "Seed fase 4 demo: portal cliente y comunicaciones")
    conn.commit()
    return {"created": True}


DEMO2_USERS = [
    ("abogado2@demo.lawlab", "Pablo Serra (demo 2)", "abogado"),
    ("equipo2@demo.lawlab", "Nuria Vidal (demo 2)", "equipo"),
    ("admin2@demo.lawlab", "Tomás Rey (demo 2)", "administracion"),
    ("cliente2@demo.lawlab", "Elena Marín (demo 2)", "cliente"),
]


def seed_phase5(conn, firm) -> dict:
    """Segundo despacho demo completo + admin de plataforma. Idempotente."""
    fid = firm["id"]
    if not store.get_user_by_email(conn, "plataforma@demo.lawlab"):
        store.create_user(conn, fid, "plataforma@demo.lawlab",
                          "Administración plataforma (demo)", "administracion",
                          hash_password(DEMO_PASSWORD), is_platform_admin=1)
    firm2 = store.get_firm_by_slug(conn, "demo2")
    if not firm2:
        firm2 = store.create_firm(conn, "demo2", "Despacho Demo Norte")
        f2 = firm2["id"]
        client = store.create_party(conn, f2, "cliente", "Elena Marín (ficticia)")
        opposing = store.create_party(conn, f2, "contraria", "Transportes Alba S.L. (ficticia)")
        users = {}
        for email, name, role in DEMO2_USERS:
            users[role] = store.create_user(
                conn, f2, email, name, role, hash_password(DEMO_PASSWORD),
                client["id"] if role == "cliente" else None)
        for title, mtype, status in (
                ("Despido — Elena Marín", "despido", "estudio"),
                ("Cantidad — Elena Marín", "cantidad", "intake")):
            matter = store.create_matter(
                conn, f2, title, mtype, status, client_party_id=client["id"],
                opposing_party_id=opposing["id"],
                responsible_user_id=users["abogado"]["id"],
                summary="Expediente ficticio del segundo despacho demo.",
                team_user_ids=[users["equipo"]["id"]])
            store.add_activity(conn, f2, matter["id"], users["equipo"]["id"],
                               "intake", "Expediente creado (demo 2)")
            store.create_document(conn, f2, matter["id"], users["equipo"]["id"],
                                  "Documento inicial (demo 2)", "otro", "demo2.txt",
                                  "Contenido ficticio del segundo despacho.")
            store.create_fee_entry(conn, f2, matter["id"], users["abogado"]["id"],
                                   "tiempo", "Estudio inicial (demo)", minutes=45)
        store.ensure_seed_holidays(conn, f2)
        store.audit(conn, f2, users["abogado"]["id"], "seed", "firm", f2,
                    "Seed segundo despacho demo ficticio")
    # Conocimiento interno ficticio y aislado del segundo despacho.
    if os.environ.get("LAWLAB_FIRM_DB_PATH") and not os.environ.get(
            "LAWLAB_KNOWLEDGE_DB_PATH"):
        conn.commit()
        return {"firm2": firm2}  # tests: no tocar la base de conocimiento real
    try:
        from . import assistant as _assistant
        from . import knowledge as _knowledge
        kconn = _knowledge.connect()
        try:
            if not _assistant.internal_status(kconn, firm2["id"]).get("documents"):
                _assistant.ingest_internal(
                    kconn, firm2["id"], "Criterio interno demo norte",
                    "Criterio interno ficticio del Despacho Demo Norte: en el "
                    "triaje de despido se pide siempre la carta, las nóminas "
                    "y la vida laboral antes de la primera reunión. " * 3)
        finally:
            kconn.close()
    except Exception:
        pass  # la demo del despacho no depende de la base de conocimiento
    conn.commit()
    return {"firm2": firm2}



def _seed_privacy(conn, firm):
    users = {u["role"]: u for u in store.list_users(conn, firm["id"])}
    clients = store.list_parties(conn, firm["id"], "cliente")
    ana = next((c for c in clients if "Ana" in c["name"]), None)
    privacy.seed_demo_privacy(conn, firm, users, ana)

if __name__ == "__main__":
    result = seed_demo()
    print("Seed demo:", "creado" if result["created"] else "ya existía",
          "-", result["firm"]["name"])
    for email, name, role in DEMO_USERS + DEMO2_USERS:
        print(f"  {role}: {email} / {DEMO_PASSWORD}")
    print(f"  plataforma: plataforma@demo.lawlab / {DEMO_PASSWORD}")

