document.addEventListener('DOMContentLoaded', () => {
    const currentUser = JSON.parse(localStorage.getItem('currentUser'));
    if (!currentUser) {
        return;
    }

    const params = new URLSearchParams(window.location.search);
    const hallId = params.get('id');
    const day = params.get('day');
    const time = params.get('time');
    const weekOffset = params.get('week') || 0;

    const hallIdPlaceholder = document.getElementById('hall-id-placeholder');
    const dateElement = document.getElementById('booking-date');
    const timeElement = document.getElementById('booking-time');
    const bookingForm = document.getElementById('booking-form');
    
    const nameInput = document.getElementById('name');
    const idInput = document.getElementById('student-id');

    if (hallId) hallIdPlaceholder.textContent = `( ${hallId} )`;
    if (day) dateElement.textContent = day; 
    if (time) timeElement.textContent = time;

    if (currentUser.role === 'teacher') {
        nameInput.value = currentUser.name;
        idInput.value = currentUser.university_id;
        nameInput.readOnly = true;
        idInput.readOnly = true;
    }

    if (bookingForm) {
        bookingForm.addEventListener('submit', async (event) => {
            event.preventDefault();

            const durationValue = document.getElementById('duration').value;

            const bookingDetails = {
                hallId: hallId,
                day: day,
                time: time,
                week: weekOffset,
                duration: durationValue, 
                userName: nameInput.value,
                userId: currentUser.id,
                purpose: document.getElementById('purpose').value
            };

            try {
                const response = await fetch('http://localhost:5000/api/bookings', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(bookingDetails)
                });

                const data = await response.json();
                if (!response.ok) {
                    throw new Error(data.error || 'فشل في إتمام الحجز');
                }

                sessionStorage.setItem('flashMessage', `تم تأكيد حجزك لقاعة ${hallId} بنجاح!`);
                window.location.href = `room-details.html?id=${hallId}`;

            } catch (error) {
                console.error('Booking failed:', error);
                sessionStorage.setItem('flashMessage', `خطأ: ${error.message}`);
            }
        });
    }
});