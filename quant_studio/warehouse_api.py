from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from .warehouse import catalog,get
from .warehouse_report import compare

class CompareRequest(BaseModel):
    ids:list[str]=Field(min_length=2,max_length=8)

def install_warehouse(app,auth,connect):
    r=APIRouter(prefix="/api/warehouse",dependencies=[Depends(auth)])
    @r.get("/catalog")
    def list_data():return catalog(connect)
    @r.post("/compare")
    def compare_data(q:CompareRequest):
        try:
            items=[]
            for ident in q.ids:
                bars,m=get(connect,ident);items.append((ident,bars,m))
            return compare(items)
        except (ValueError,TypeError) as e:raise HTTPException(400,str(e)[:200])
        except KeyError:raise HTTPException(404,"Unknown snapshot")
    app.include_router(r)
