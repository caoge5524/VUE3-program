// 显示层统一使用中国标准时间，并将计价的整数分格式化为元。
import dayjs from 'dayjs'
import utc from 'dayjs/plugin/utc'

dayjs.extend(utc)

export const today = (daysAhead = 0) => dayjs().utcOffset(480).add(daysAhead, 'day').format('YYYY-MM-DD')
export const clock = (value) => value ? dayjs(value).utcOffset(480).format('HH:mm') : '—'
export const railwayDate = (value) => value ? dayjs(value).utcOffset(480).format('YYYY-MM-DD') : ''
export const shortDate = (value) => dayjs(value).utcOffset(480).format('MM 月 DD 日')
export const money = (fen) => `¥ ${(fen / 100).toFixed(2)}`
export const ticketTypes = {
  adult: '全价票', student: '学生优惠票', military: '持证优待票', child: '儿童优惠票', free_child: '免票儿童（不占座）',
}
export const ticketLabel = (type) => ticketTypes[type] || '原订单车票'
export const seatLabel = (kind) => ({ first: '一等座', second: '二等座' })[kind] || kind
export const dateTime = (value) => value ? dayjs(value).utcOffset(480).format('YYYY-MM-DD HH:mm') : '—'

export function duration(minutes) {
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return hours ? `${hours}时${rest.toString().padStart(2, '0')}分` : `${rest}分钟`
}

export function dayDelta(from, to) {
  return dayjs(railwayDate(to)).diff(dayjs(railwayDate(from)), 'day')
}
