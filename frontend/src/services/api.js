import axios from 'axios'
export const api=axios.create({baseURL:import.meta.env.VITE_API_URL||'http://localhost:8000/api',withCredentials:true,headers:{'X-Requested-With':'XMLHttpRequest'}})
export const messageOf=(error)=>error?.response?.data?.detail||error?.message||'Something went wrong'

