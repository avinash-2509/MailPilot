import {LoaderCircle} from 'lucide-react'
export function Button({variant='primary',loading=false,className='',children,...props}){return <button className={`${variant==='primary'?'btn-primary':'btn-secondary'} ${className}`} disabled={loading||props.disabled}{...props}>{loading&&<LoaderCircle size={16} className="animate-spin"/>}{children}</button>}
export function Card({className='',children}){return <section className={`card ${className}`}>{children}</section>}
export function Empty({icon:Icon,title,body,action}){return <div className="flex min-h-56 flex-col items-center justify-center p-8 text-center"><div className="mb-4 rounded-2xl bg-brand-50 p-3 text-brand-600"><Icon size={24}/></div><h3 className="text-lg font-bold">{title}</h3><p className="mt-2 max-w-md text-sm text-slate-500">{body}</p>{action&&<div className="mt-5">{action}</div>}</div>}
export function Alert({children,type='error'}){return <div className={`rounded-xl border p-3 text-sm ${type==='error'?'border-red-200 bg-red-50 text-red-700':'border-blue-200 bg-blue-50 text-blue-700'}`}>{children}</div>}
export const priorityClass=(p)=>p==='Urgent'?'bg-red-100 text-red-700':p==='High'?'bg-amber-100 text-amber-700':p==='Medium'?'bg-blue-100 text-blue-700':'bg-slate-100 text-slate-600'

