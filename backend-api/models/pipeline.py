from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import date

# ---------------------------------------------------------
# Fase 2: Extracción JSON (Ollama Structured Output)
# ---------------------------------------------------------
class ExtractedCaseData(BaseModel):
    """
    Modelo estricto que forzamos a Ollama a devolver en formato JSON 
    durante la fase de lectura de la carta de despido / nómina.
    """
    start_date: Optional[date] = Field(None, description="Fecha de inicio del contrato en formato YYYY-MM-DD")
    end_date: Optional[date] = Field(None, description="Fecha de finalización del contrato (despido) en formato YYYY-MM-DD")
    salary: Optional[float] = Field(None, description="Salario bruto mensual en euros")
    dismissal_reason: Optional[str] = Field(None, description="Causa del despido alegada por la empresa")
    is_disciplinary: Optional[bool] = Field(None, description="¿Es un despido disciplinario?")

# ---------------------------------------------------------
# Fase 4: Salida del Pipeline (Ejecución final)
# ---------------------------------------------------------
class CalculationsSummary(BaseModel):
    """Cifra final y su desglose: el abogado debe poder auditar el cálculo,
    no solo ver un total. Los campos de desglose llevan valor por defecto
    para que los cálculos guardados por versiones anteriores sigan leyéndose."""
    daily_salary: float
    total_days_worked: int
    improcedente_final: float
    objetivo_final: float
    months_pre_reform: int = 0
    months_post_reform: int = 0
    improcedente_uncapped: float = 0.0
    improcedente_cap: float = 0.0
    improcedente_capped: bool = False
    objetivo_uncapped: float = 0.0
    objetivo_cap: float = 0.0
    objetivo_capped: bool = False

class ExtractionResponse(BaseModel):
    """
    Salida de la fase de extracción. NO contiene cálculos: los datos
    propuestos deben ser confirmados por una persona antes de calcular.
    """
    extracted_data: ExtractedCaseData
    requires_confirmation: bool = True
    errors: List[str] = []
    warnings: List[str] = []

class ConfirmCaseRequest(BaseModel):
    """Datos ya revisados y confirmados por el abogado o su equipo."""
    start_date: date
    end_date: date
    salary: float = Field(..., gt=0, description="Salario bruto mensual confirmado")
    dismissal_reason: Optional[str] = None
    is_disciplinary: Optional[bool] = None
    generate_draft: bool = True
    case_id: Optional[str] = None

class PipelineResponse(BaseModel):
    """
    Estructura JSON final que el backend devuelve a la App de Swift (macOS).
    """
    summary: str = Field(..., description="Resumen ejecutivo del caso")
    extracted_data: ExtractedCaseData = Field(..., description="Datos duros extraídos de los PDFs")
    calculations: CalculationsSummary = Field(..., description="Cálculos matemáticos puros (Take Profit)")
    draft: str = Field(..., description="Borrador de la demanda o papeleta generado por IA")
