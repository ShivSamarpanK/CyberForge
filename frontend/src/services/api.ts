import axios from 'axios'
export const api = axios.create({})
export const imgUrl = (u?: string) => !u ? '' : u.startsWith('/uploads') ? `http://localhost:8000${u}` : u
