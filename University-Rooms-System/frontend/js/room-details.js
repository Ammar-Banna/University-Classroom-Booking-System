document.addEventListener('DOMContentLoaded', async () => {
    
    // --- 1. جلب بيانات المستخدم الحالي ---
    const currentUser = JSON.parse(localStorage.getItem('currentUser'));
    if (!currentUser) return; // auth.js سيقوم بالباقي

    // --- 2. جلب البيانات الثابتة للقاعة ---
    async function fetchHallDetails(hallId) {
        try {
            const response = await fetch('http://localhost:5000/api/halls', { cache: 'no-cache' });
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            const allHalls = await response.json();
            return allHalls[hallId] || null;
        } catch (error) {
            console.error('Failed to fetch hall details:', error);
            return null;
        }
    }

    // --- 3. جلب الجدول الزمني للأسبوع المطلوب ---
    async function fetchSchedule(hallId, weekOffset) {
        try {
            const response = await fetch(`http://localhost:5000/api/schedule/${hallId}?week_offset=${weekOffset}`, { cache: 'no-cache' });
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            return await response.json();
        } catch (error) {
            console.error('Failed to fetch schedule:', error);
            return null;
        }
    }

    // --- متغيرات الحالة ---
    let currentWeekOffset = 0;
    const params = new URLSearchParams(window.location.search);
    const hallId = params.get('id');
    const container = document.querySelector('.hall-details-container');

    // --- تحديد العناصر ---
    const pageTitle = document.querySelector('title');
    const mainHeader = document.getElementById('hall-title');
    const hallCapacityElem = document.getElementById('hall-capacity');
    const hallStatusElem = document.getElementById('hall-status');
    const scheduleBody = document.getElementById('schedule-body');
    const weekTitleElem = document.getElementById('week-title');
    const prevWeekBtn = document.getElementById('prev-week-btn');
    const nextWeekBtn = document.getElementById('next-week-btn');

    // --- 4. عرض البيانات الأساسية (تنفذ مرة واحدة) ---
    const hall = await fetchHallDetails(hallId);
    if (!hallId || !hall) {
        if(container) container.innerHTML = '<h2>خطأ: القاعة غير موجودة</h2><p>الرجاء التأكد من الرابط والمحاولة مرة أخرى.</p>';
        return;
    }

    pageTitle.textContent = `القاعة الدراسية ${hallId} | نظام حجز القاعات`;
    mainHeader.textContent = hallId;
    hallCapacityElem.textContent = `${hall.capacity} طالب`;
    
    // --- 5. دالة لإعادة رسم الجدول (تم تعديلها بالكامل) ---
    async function renderScheduleForWeek(weekOffset) {
        scheduleBody.innerHTML = '<tr><td colspan="6">جاري تحميل الجدول...</td></tr>';
        
        const schedule = await fetchSchedule(hallId, weekOffset);
        if (!schedule) {
            scheduleBody.innerHTML = '<tr><td colspan="6">خطأ في تحميل الجدول.</td></tr>';
            return;
        }

        const now = new Date();
        const currentDayIndex = now.getDay();
        const currentHour = now.getHours();
        
        const timeSlots = ['08:00-09:00', '09:00-10:00', '10:00-11:00', '11:00-12:00', '12:00-01:00', '01:00-02:00', '02:00-03:00', '03:00-04:00', '04:00-05:00', '05:00-06:00', '06:00-07:00'];
        const days = ['الأحد', 'الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس'];
        let tableHTML = '';
        let isAnySlotAvailable = false;
        
        timeSlots.forEach(time => {
            tableHTML += '<tr>';
            tableHTML += `<td class="time-slot">${time}</td>`;
            
            days.forEach((day, dayIndex) => {
                // --- منطق التحقق الجديد ---
                const booking = schedule[day] ? schedule[day][time] : null;
                const isBooked = (booking != null);
                
                let isPastSlot = false;
                if (weekOffset === 0) {
                    let slotStartHour = parseInt(time.split(':')[0]);
                    if (slotStartHour >= 1 && slotStartHour <= 7) slotStartHour += 12;
                    isPastSlot = (dayIndex < currentDayIndex) || (dayIndex === currentDayIndex && slotStartHour < currentHour);
                }
                
                if (isPastSlot) {
                    tableHTML += '<td class="unavailable">انتهى الوقت</td>';
                } else if (isBooked) {
                    if (booking.user_id === currentUser.id) {
                        // هذا حجزي: أضف زر إلغاء
                        tableHTML += `<td><button class="btn-cancel-slot" data-booking-id="${booking.booking_id}">إلغاء الحجز<br>(${booking.user_name})</button></td>`;
                    } else {
                        // حجز شخص آخر: اعرض اسمه
                        tableHTML += `<td class="booked-other">${booking.user_name}</td>`;
                    }
                } else {
                    // خانة متاحة
                    tableHTML += `<td><button class="btn-book-slot" data-day="${day}" data-time="${time}">حجز</button></td>`;
                    if (weekOffset === 0) isAnySlotAvailable = true;
                }
            });
            tableHTML += '</tr>';
        });
        
        scheduleBody.innerHTML = tableHTML;
        weekTitleElem.textContent = weekOffset === 0 ? 'الأسبوع الحالي' : `الأسبوع القادم (+${weekOffset})`;
        prevWeekBtn.disabled = (weekOffset === 0);
        nextWeekBtn.disabled = (weekOffset >= 3);
        
        // تفعيل الأزرار (حجز أو إلغاء)
        attachListeners(hallId);
    }

    // --- 6. دوال تفعيل الأزرار (تم تعديلها) ---
    function attachListeners(hallId) {
        // تفعيل أزرار الحجز
        document.querySelectorAll('.btn-book-slot').forEach(button => {
            button.addEventListener('click', (event) => {
                const day = event.target.dataset.day;
                const time = event.target.dataset.time;
                window.location.href = `reservation.html?id=${hallId}&day=${day}&time=${time}&week=${currentWeekOffset}`;
            });
        });

        // تفعيل أزرار الإلغاء
        document.querySelectorAll('.btn-cancel-slot').forEach(button => {
            button.addEventListener('click', async (event) => {
                const bookingId = event.target.dataset.bookingId;
                handleCancelBooking(bookingId);
            });
        });
    }

    // --- 7. دالة جديدة لإلغاء الحجز ---
    async function handleCancelBooking(bookingId) {
        if (!confirm('هل أنت متأكد أنك تريد إلغاء هذا الحجز؟')) {
            return;
        }

        try {
            const response = await fetch(`http://localhost:5000/api/bookings/${bookingId}`, {
                method: 'DELETE'
            });

            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || 'فشل إلغاء الحجز');
            }

            showNote('تم إلغاء الحجز بنجاح!');
            // أعد رسم الجدول ليظهر التحديث
            renderScheduleForWeek(currentWeekOffset); 

        } catch (error) {
            console.error('Failed to cancel booking:', error);
            showNote(`خطأ: ${error.message}`);
        }
    }

    // --- 8. ربط أزرار التنقل ---
    nextWeekBtn.addEventListener('click', () => {
        currentWeekOffset++;
        renderScheduleForWeek(currentWeekOffset);
    });
    prevWeekBtn.addEventListener('click', () => {
        if (currentWeekOffset > 0) {
            currentWeekOffset--;
            renderScheduleForWeek(currentWeekOffset);
        }
    });

    // --- 9. العرض الأولي للجدول ---
    renderScheduleForWeek(currentWeekOffset);
});