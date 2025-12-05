from django.contrib import messages
from django.shortcuts import render,redirect
from django.urls import reverse
from.import models
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.conf import settings
import razorpay
from .models import Appointment, Doctor, UploadedImage, PatientSubmission, InteractionReport, Transaction, FeedbackUser, FeedbackDoctor
from .drug_processor import analyze_drug
from .groq_checker import query_groq_interactions
from .ml_model import predict_interaction_probability
import io, base64, requests, json, uuid
from django.core.mail import send_mail, BadHeaderError
from django.utils import timezone
from datetime import timedelta
from django.views.decorators.csrf import csrf_exempt
from django.core.exceptions import ObjectDoesNotExist

def drug_analysis_view(request):
    results = []
    comparison = None

    if request.method == 'POST':
        # Medicine 1
        drug_name1 = request.POST.get('drug_name1', '').strip()
        drug_file1 = request.FILES.get('drug_file1')
        results.append(analyze_drug(drug_name1, drug_file1))

        # Medicine 2
        drug_name2 = request.POST.get('drug_name2', '').strip()
        drug_file2 = request.FILES.get('drug_file2')
        results.append(analyze_drug(drug_name2, drug_file2))
        
        # Compare with another drug using Groq
        comparison = None

        # Check if API key is configured
        if not hasattr(settings, 'GROQ_API_KEY') or not settings.GROQ_API_KEY:
            comparison = "Error: Groq API key not configured. Please check your .env file."
        else:
            headers = {
                "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                "Content-Type": "application/json"
            }
            
            prompt = f"""
            I have two drugs: {drug_name1} and {drug_name2}. Clearly state either "Safe" or "Not Safe" if we eat them together.
            Then, in 2-3 sentences, briefly explain why and mention any possible side effects.
            Do not use bold or special formatting."""
            
            payload = {
                "model": "meta-llama/llama-4-scout-17b-16e-instruct",
                "messages": [
                    {"role": "system", "content": "You are a medical assistant and drug safety expert."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.3
            }

            try:
                response = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=30
                )

                if response.status_code == 200:
                    data = response.json()
                    print("Groq raw response:", data)  # Debugging

                    # Try extracting content safely
                    try:
                        comparison = data["choices"][0]["message"]["content"]
                    except KeyError:
                        try:
                            comparison = data["choices"][0]["messages"][0]["content"]
                        except KeyError:
                            try:
                                comparison = data["choices"][0]["message"]["content"][0]["text"]
                            except Exception:
                                comparison = str(data)
                else:
                    comparison = f"Error from Groq API: {response.status_code} - {response.text}"
                    
            except requests.exceptions.RequestException as e:
                comparison = f"Network error: {str(e)}"
            except Exception as e:
                comparison = f"Unexpected error: {str(e)}"
                
        print('comparison', comparison)
   
    return render(request, 'analysis.html', {'results': results, 'comparison': comparison})

# Create your views here.
def index(request):
    return render(request, 'index.html')

def home(request):
    return render(request, 'home.html')
 
def freg(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        phone = request.POST.get('phone')
        password = request.POST.get('password')
        if models.reg.objects.filter(email=email).exists():
            alert = "<script>alert('Email already exists');window.location.href ='/reg/';</script>"
            return HttpResponse(alert)
        try:
            new_user = models.reg(username=username, password=password, email=email, phone=phone)
            new_user.save()
            return redirect('login')
        except:
            alert = "<script>alert('Error');window.location.href = '/reg/';</script>"
            return HttpResponse(alert)
    return render(request, 'reg.html')

def login(request):
    if request.method == 'POST':
        email = request.POST.get('email')
        password = request.POST.get('password')
        try:
            new_user = models.reg.objects.get(email=email, password=password)
        except:
            return HttpResponse(f"""<script>alert('Invalid email or password:');window.location.href = '/login/';</script>""")
        if new_user:
            email = request.session['email'] = email
            return redirect('home')
    return render(request, 'login.html')

def profile_user(request):
    if 'email' in request.session:
        email = request.session['email']
        try:
            us = models.reg.objects.get(email=email)
            prf = models.reg.objects.filter(email=us.email)
            return render(request, 'profile_user.html', {'prf': prf})
        except models.reg.DoesNotExist:
            alert = "<script>alert('User not found. Please log in again.');window.location.href = '/login/';</script>"
            return HttpResponse(alert)
    else:
        return redirect('login')

def update_profile(request):
    if 'email' in request.session:
        email = request.session['email']
        try:
            user = models.reg.objects.get(email=email)
            if request.method == 'POST':
                user.username = request.POST.get('username')
                user.email = request.POST.get('email')
                user.phone = request.POST.get('phone')
                user.password = request.POST.get('password')
                user.save()
                return redirect('profile_user')
            return render(request, 'update_profile.html', {'user': user})
        except models.reg.DoesNotExist:
            alert = "<script>alert('User not found. Please log in again.');window.location.href = '/login/';</script>"
            return HttpResponse(alert)
    else:
        return redirect('/login/')

def logout(request):
    request.session.flush()
    return render(request, 'index.html')

def userlist(request):
    user = models.reg.objects.all()
    return render(request, 'userlist.html', {'user': user})

def deleteuser(request, id):
    data = models.reg.objects.get(id=id)
    data.delete()
    return redirect('userlist')

def admin_login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        # Replace these credentials with your actual admin credentials
        admin_username = "admin"
        admin_password = "admin123"

        if username == admin_username and password == admin_password:
            # Clear user session data to avoid conflicts
            if 'email' in request.session:
                del request.session['email']

            # Set admin session
            request.session['admin'] = username
            messages.success(request, "Admin login successful!")
            return redirect('dashboard')
        else:
            messages.error(request, "Invalid username or password.")
            return redirect('admin_login')
    return render(request, 'admin_login.html')

def admin_logout(request):
    if 'admin' in request.session:
        del request.session['admin']
    messages.success(request, "Admin logged out successfully.")
    return redirect('admin_login')

# Admin Dashboard
def dashboard(request):
    if 'admin' in request.session:
        users = models.reg.objects.all()
        return render(request, 'dashboard.html', {'users': users})
    else:
        return redirect('admin_login')

def doctor_reg(request):
    if request.method == 'POST':
        # Retrieve form data
        full_name = request.POST.get('name')
        license_no = request.POST.get('license_no')
        certificate = request.FILES.get('certificate')
        email = request.POST.get('email')
        phone = request.POST.get('phone')
        specialization = request.POST.get('specialization')
        experience = request.POST.get('experience')
        password = request.POST.get('password')
        confirm_password = request.POST.get('confirm_password')

        # Validate passwords
        if password != confirm_password:
            messages.error(request, 'Passwords do not match.')
            return redirect('doctor_reg')

        # Check if the email is already registered
        if Doctor.objects.filter(email=email).exists():
            messages.error(request, 'Email is already registered.')
            return redirect('doctor_reg')

        try:
            # Save the doctor to the database
            new_doctor = Doctor(
                full_name=full_name,
                license_no=license_no,
                certificate=certificate,
                email=email,
                phone=phone,
                specialization=specialization,
                experience=experience,
                password=password
            )
            new_doctor.save()
            messages.success(request, 'Doctor registered successfully!')
            return redirect('/doctor_login/')
        except Exception as e:
            messages.error(request, f'Invalid email or password: {e}')
            return redirect('doctor_login')

    return render(request, 'doctor_reg.html')

def doctor_login(request):
    if request.method == 'POST':
        email = request.POST.get('email')
        password = request.POST.get('password')
        try:
            new_user = Doctor.objects.get(email=email, password=password)
        except:
            return HttpResponse(f"""<script>alert('Invalid email or password:');window.location.href = '/doctor_reg/';</script>""")
        if new_user:
            email = request.session['email'] = email
            return redirect('d_home')
    return render(request, 'doctor_login.html')

def list(request):
    doctors = Doctor.objects.all()
    print(doctors)
    return render(request, 'doctor.html', {'doc': doctors})

def d_home(request):
    return render(request, 'd_home.html')

def doctor_view(request, doctor_id):
    doctor = get_object_or_404(Doctor, id=doctor_id)
    return render(request, 'doctor/', {'doctor': doctor})

def profile_doctor(request):
    email=request.session.get('email')
    doc=Doctor.objects.get(email=email)
    return render(request, 'profile_doctor.html', {'doc': doc})

def doc_proupdate(request):
    email=request.session.get('email')
    doc=Doctor.objects.get(email=email)
    if request.method == 'POST':
        doc.full_name = request.POST.get('full_name')
        doc.license_no = request.POST.get('license_no')
        if 'certificate' in request.FILES:
            doc.certificate = request.FILES['certificate']
        doc.email = request.POST.get('email')
        doc.phone = request.POST.get('phone')
        doc.specialization = request.POST.get('specialization')
        doc.experience = request.POST.get('experience')
        doc.save()
        return redirect('profile_doctor')
    return render(request, 'doc_proupdate.html', {'doc': doc})

def doctor_list(request):
    doctors = Doctor.objects.all()
    return render(request,'doctor_list.html', {'doctors': doctors})

def delete_doctor(request, id):
    data = models.Doctor.objects.get(id=id)
    data.delete()
    return redirect('doctor_list')

def listingdoc(request):
    doctors = Doctor.objects.all()
    return render(request, 'listingdoc.html', {'doctor': doctors})

def stingdoc(request):
    if 'email' in request.session:
        email = request.session['email']
        print(email)
        doctors = Appointment.objects.filter(doctor__email=email)
        return render(request, 'stingdoc.html', {'doctor': doctors})
    else:
        return redirect('doctor_login')

def bookappointment(request):
    if request.method == "POST":
        # Get logged-in user's email from session
        email = request.session.get('email')
        print("dfd",email)
        
        if email:
            e = models.reg.objects.get(email=email)
            
            # Get other appointment details from the POST request
            patient_name = request.POST.get('patient_name')
            age = request.POST.get('age')
            phone_number = request.POST.get('phone_number')
            gender = request.POST.get('gender')
            location = request.POST.get('location')
            time = request.POST.get('time')
            date = request.POST.get('date')
            doctor_id = request.POST.get('doctor_name')
            
            # Get the Doctor object using the doctor_id
            try:
                doctor = Doctor.objects.get(id=doctor_id)
            except Doctor.DoesNotExist:
                return HttpResponse('Doctor not found.')

            # Check if the time slot is already taken
            existing_booking = models.Appointment.objects.filter(doctor=doctor, date=date, time=time).exists()
            if existing_booking:
                return HttpResponse('This time slot is already taken. Please choose another time.')
            try:
                appointment = models.Appointment(
                    patient_name=patient_name,
                    email=email,
                    age=age,
                    phone_number=phone_number,
                    gender=gender,
                    location=location,
                    time=time,
                    date=date,
                    doctor=doctor,
                    reg=e,
                )
                appointment.save()
                
                return redirect('paybooking')
            except Exception as e:
                print("dfd",e)
            

    doctors = models.Doctor.objects.all()
    return render(request, 'bookappointment.html', {'doctor': doctors})

def appointment_detail(request, id):
    appointment = get_object_or_404(Appointment, id=id)
    return render(request, 'appointment.html', {'appointment': appointment})

def send_appointment_notification(patient_email, status):
    subject = f"Your Appointment Status: {status}"
    message = f"Dear Patient,\n\nYour appointment has been {status.lower()} by the doctor."
    try:
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [patient_email],
            fail_silently=False,
        )
        print("Email sent successfully to:", patient_email)
    except BadHeaderError:
        print("Invalid header found while sending email.")
    except Exception as e:
        print(f"Error sending email: {e}")

def reject_appointment(request, id):
    appointment = get_object_or_404(Appointment, id=id)

    # Change the status to 'Rejected'
    appointment.status = 'Rejected'
    appointment.save()

    # Send email notification to the patient
    send_appointment_notification(appointment.email, "Rejected")

    # Redirect to doctor home
    return redirect('d_home')

def approve_appointment(request, id):
    appointment = get_object_or_404(Appointment, id=id)

    # Change the status to 'Approved'
    appointment.status = 'Approved'
    appointment.save()

    # Send email notification to the patient
    send_appointment_notification(appointment.email, "Approved")

    # Redirect to doctor home
    return redirect('d_home')

def send_appointment_reminder(appointment):
    """Send email reminder 1 day before the appointment."""
    patient_email = appointment.email
    subject = 'Appointment Reminder'
    message = f"Hello {appointment.patient_name},\n\nThis is a reminder that your appointment with Dr. {appointment.doctor.full_name} is tomorrow ({appointment.date}) at {appointment.time}.\n\nPlease make sure to be on time."
    
    send_mail(
        subject,
        message,
        settings.EMAIL_HOST_USER,
        [patient_email],
        fail_silently=False,
    )

def send_daily_reminders():
    """Send reminders for all appointments scheduled for the next day."""
    today = timezone.now().date()
    appointments = Appointment.objects.filter(date=today + timedelta(days=1))

    for appointment in appointments:
        send_appointment_reminder(appointment)

def paybooking(request):
    if 'email' in request.session:
        email = request.session['email']
        print(email)
        book = Appointment.objects.filter(reg__email=email)
        print(book)
        return render(request, 'paybooking.html', {'book': book})
    else:
        return redirect('login')

def initiate_payment(request, appointment_id):
    try:
        # Check if Razorpay keys are configured
        if not hasattr(settings, 'RAZOR_KEY_ID') or not settings.RAZOR_KEY_ID:
            return HttpResponse("Razorpay key not configured", status=500)
        if not hasattr(settings, 'RAZOR_KEY_SECRET') or not settings.RAZOR_KEY_SECRET:
            return HttpResponse("Razorpay secret not configured", status=500)
            
        # Initialize Razorpay client
        client = razorpay.Client(auth=(settings.RAZOR_KEY_ID, settings.RAZOR_KEY_SECRET))
        
        # Get appointment
        appointment = Appointment.objects.get(id=appointment_id)
        
        # Create order data
        order_amount = 500 * 100  # Convert to paise
        order_currency = 'INR'
        order_data = {
            'amount': order_amount,
            'currency': order_currency,
            'payment_capture': 1
        }
        
        # Create Razorpay order
        order = client.order.create(data=order_data)
        
        # Store order_id in session for verification later
        request.session['order_id'] = order['id']
        request.session['appointment_id'] = appointment_id
        
        # Prepare payment data for template
        payment_data = {
            'order_id': order['id'],
            'amount': order_amount,
            'currency': order_currency,
            'razor_key': settings.RAZOR_KEY_ID,
            'appointment': appointment,
            'callback_url': request.build_absolute_uri(reverse('payment_callback')),
        }
        
        return render(request, 'payment.html', payment_data)
        
    except ObjectDoesNotExist:
        return HttpResponse("Appointment not found", status=404)
    except Exception as e:
        print(f"Payment initiation error: {str(e)}")
        return HttpResponse("Error initiating payment", status=500)

@csrf_exempt
def payment_callback(request):
    try:
        # Get the raw post data
        if request.method == "POST":
            # Get payment data
            payment_data = json.loads(request.body)
            payment_id = payment_data.get('razorpay_payment_id')
            order_id = payment_data.get('razorpay_order_id')
            signature = payment_data.get('razorpay_signature')
            appointment_id = request.session.get('appointment_id')

            # Check if Razorpay keys are configured
            if not hasattr(settings, 'RAZOR_KEY_ID') or not settings.RAZOR_KEY_ID:
                return JsonResponse({'status': 'Failed', 'error': 'Razorpay key not configured'})
            if not hasattr(settings, 'RAZOR_KEY_SECRET') or not settings.RAZOR_KEY_SECRET:
                return JsonResponse({'status': 'Failed', 'error': 'Razorpay secret not configured'})

            # Initialize Razorpay client
            client = razorpay.Client(auth=(settings.RAZOR_KEY_ID, settings.RAZOR_KEY_SECRET))

            # Verify payment signature
            try:
                client.utility.verify_payment_signature({
                    'razorpay_payment_id': payment_id,
                    'razorpay_order_id': order_id,
                    'razorpay_signature': signature
                })
            except Exception as e:
                print(f"Signature verification failed: {str(e)}")
                return JsonResponse({'status': 'Failed', 'error': 'Invalid signature'})

            # Get appointment
            try:
                appointment = Appointment.objects.get(id=appointment_id)
            except Appointment.DoesNotExist:
                return JsonResponse({'status': 'Failed', 'error': 'Appointment not found'})

            # Save transaction
            transaction = models.Transaction.objects.create(
                appointment=appointment,
                payment_id=payment_id,
                order_id=order_id,
                signature=signature,
                amount=500,
                status='Success'
            )

            # Update appointment status
            appointment.paymentstatus = 'Paid'
            appointment.save()

            return JsonResponse({
                'status': 'Success',
                'redirect_url': reverse('paybooking')
            })

    except json.JSONDecodeError:
        return JsonResponse({'status': 'Failed', 'error': 'Invalid JSON'})
    except Exception as e:
        print(f"Payment callback error: {str(e)}")
        return JsonResponse({'status': 'Failed', 'error': str(e)})

    return JsonResponse({'status': 'Failed', 'error': 'Invalid request method'})

def submit_feedback(request):
    email=request.session.get('email')
    user=models.reg.objects.get(email=email)
    if request.method == 'POST':
        feedback_text = request.POST.get('feedback_text')
        rating = request.POST.get('rating')

        # Simple validation (ensure both fields are filled)
        if not feedback_text or not rating:
            messages.error(request, 'All fields are required.')
        else:
            try:
                rating = int(rating)
                if rating < 1 or rating > 5:
                    raise ValueError("Rating must be between 1 and 5.")
            except ValueError:
                messages.error(request, 'Invalid rating. Please choose a valid rating (1-5).')
            else:
                # Save feedback to the database
                feedback = FeedbackUser.objects.create(
                    user=user,
                    feedback_text=feedback_text,
                    rating=rating
                )
                messages.success(request, 'Thank you for your feedback!')
                return redirect('submit_feedback')

    return render(request, 'submit_feedback.html')

def doctor_feedback(request):
    email=request.session.get('email')
    doc=Doctor.objects.get(email=email)
    if request.method == 'POST':
        feedback_text = request.POST.get('feedback_text')
        rating = request.POST.get('rating')

        # Simple validation (ensure both fields are filled)
        if not feedback_text or not rating:
            messages.error(request, 'All fields are required.')
        else:
            try:
                rating = int(rating)
                if rating < 1 or rating > 5:
                    raise ValueError("Rating must be between 1 and 5.")
            except ValueError:
                messages.error(request, 'Invalid rating. Please choose a valid rating (1-5).')
            else:
                # Save feedback to the database
                feedback = FeedbackDoctor.objects.create(
                    doc=doc,
                    feedback_text=feedback_text,
                    rating=rating
                )
                messages.success(request, 'Thank you for your feedback!')
                return redirect('doctor_feedback')

    return render(request, 'doctor_feedback.html')

def feedbacklist(request):
    feedback_users=FeedbackUser.objects.all()
    feedback_doctors=FeedbackDoctor.objects.all()
    context = {
        'feedback_users': feedback_users,
        'feedback_doctors': feedback_doctors,
    }
    return render(request, 'feedbacklist.html', context)

def delfeed_user(request, id):
    data = FeedbackUser.objects.get(id=id)
    data.delete()
    return redirect('feedbacklist')

def delfeed_doc(request, id):
    data = FeedbackDoctor.objects.get(id=id)
    data.delete()
    return redirect('feedbacklist')

def initiate_video_call(request, appointment_id):
    """
    Initiates a video call for a specific appointment and sends an email to the patient
    with the link to join the call.
    """
    # Get the appointment object
    appointment = get_object_or_404(Appointment, id=appointment_id)
    
    # Generate a unique room ID using the appointment ID and a random UUID
    room_id = f"appt-{appointment_id}-{uuid.uuid4().hex[:8]}"
    
    # Create the video call link for the doctor
    doctor_call_url = request.build_absolute_uri(
        reverse('video_call') + f'?roomID={room_id}'
    )
    
    # Create the video call link for the patient
    patient_call_url = request.build_absolute_uri(
        reverse('video_call') + f'?roomID={room_id}'
    )
    
    # Get patient email
    patient_email = appointment.email
    patient_name = appointment.patient_name
    doctor_name = appointment.doctor.full_name
    
    # Check if email settings are configured
    if not hasattr(settings, 'EMAIL_HOST_USER') or not settings.EMAIL_HOST_USER:
        messages.error(request, "Email configuration is missing. Cannot send video call link.")
        return redirect('d_home')
    
    # Send email to the patient with the video call link
    subject = f"Video Consultation Link with Dr. {doctor_name}"
    message = f"""
    Dear {patient_name},
    
    Your video consultation with Dr. {doctor_name} has been scheduled.
    
    Date: {appointment.date}
    Time: {appointment.time}
    
    Please click on the link below to join the video call at the scheduled time:
    {patient_call_url}
    
    Best regards,
    Medical Center Team
    """
    
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=[patient_email],
            fail_silently=False,
        )
        messages.success(request, f"Video call link sent to {patient_email}")
    except Exception as e:
        messages.error(request, f"Failed to send email: {str(e)}")
    
    # Redirect the doctor to the video call page
    return redirect('video_call')

def video_call(request):
    """Render the video call page"""
    id = request.session.get('email')
    
    # Get the user's name based on session
    if id:
        try:
            user = Doctor.objects.get(email=id)
            user_name = user.full_name
        except:
            user = models.reg.objects.get(email=id)
            user_name = user.username
    else:
        return JsonResponse({'error': 'Unauthorized'}, status=403)
        
    context = {
        'user_name': user_name
    }
    return render(request, 'videocall.html', context)

def payhistory(request):
    obj=Transaction.objects.all()
    return render(request,'payhistory.html',{'obj':obj})

def delete_transaction(request, transaction_id):
    transaction = get_object_or_404(Transaction, id=transaction_id)
    transaction.delete()
    messages.success(request, "Transaction deleted successfully.")
    return redirect("payhistory")

def admin_report(request):
    doctor_stats = (
        Appointment.objects.values('doctor__full_name')
        .annotate(
            total_bookings=Count('id'),
            total_revenue=Sum('transaction__amount'),
            avg_rating=Avg('doctor__feedbackdoctor__rating'),
        )
        .order_by('-total_bookings')
    )

    return render(request, 'admin_report.html', {'doctor_stats': doctor_stats})

VISION_MODEL = "meta-llama/llama-3.2-90b-vision"

def upload_image(request):
    if request.method == 'POST':
        image = request.FILES.get('image')
        if image:
            # Save uploaded image
            obj = UploadedImage.objects.create(image=image)

            # Ensure image URL is publicly accessible
            image_url = request.build_absolute_uri(obj.image.url)

            prompt = """
            You are a medical assistant. Identify the medicine from the uploaded image and provide:
            1. Medicine Name
            2. Usage in 2-3 sentences

            Output format:
            Medicine Name: <name>
            Usage: <usage>
            """

            payload = {
                "model": VISION_MODEL,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": image_url},
                            {"type": "text", "text": prompt}
                        ]
                    }
                ],
                "max_tokens": 300
            }

            # Check if API key is configured
            if not hasattr(settings, 'GROQ_API_KEY') or not settings.GROQ_API_KEY:
                return render(request, 'image_list.html', {
                    'medicine': 'Unknown',
                    'usage': 'Error: Groq API key not configured. Please check your .env file.',
                    'image_url': obj.image.url
                })

            headers = {
                "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                "Content-Type": "application/json"
            }

            try:
                response = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    json=payload,
                    headers=headers,
                    timeout=30
                )

                data = response.json()

                if "choices" in data:
                    result_text = data["choices"][0]["message"]["content"]

                    # Simple parsing of medicine name and usage
                    med_name, usage = "Unknown", "Not available"
                    for line in result_text.splitlines():
                        if "medicine" in line.lower():
                            med_name = line.split(":", 1)[-1].strip()
                        if "usage" in line.lower():
                            usage = line.split(":", 1)[-1].strip()
                else:
                    result_text = f"Groq API error: {data}"
                    med_name, usage = "Unknown", result_text

                return render(request, 'image_list.html', {
                    'medicine': med_name,
                    'usage': usage,
                    'image_url': obj.image.url
                })

            except Exception as e:
                return render(request, 'image_list.html', {
                    'medicine': 'Unknown',
                    'usage': f'Error processing image: {str(e)}',
                    'image_url': obj.image.url
                })

    return render(request, 'upload.html')

def image_list(request):
    images = UploadedImage.objects.all()
    return render(request, 'image_list.html', {'images': images})

def process_input(request):
    """
    Show form (no forms.py). Accept POST with fields:
    - name, age, gender, allergies, pregnant (on/off), smokes (on/off), drinks (on/off), medicines_text
    """
    if request.method == "POST":
        # Read fields directly from request.POST
        name = request.POST.get("name", "").strip()
        age = int(request.POST.get("age") or 0)
        gender = request.POST.get("gender", "O")
        allergies = request.POST.get("allergies", "").strip()
        pregnant = True if request.POST.get("pregnant") == "on" else False
        smokes = True if request.POST.get("smokes") == "on" else False
        drinks = True if request.POST.get("drinks") == "on" else False
        medicines_text = request.POST.get("medicines_text", "").strip()

        # Basic validation
        if not name or age <= 0 or not medicines_text:
            messages.error(request, "Please provide name, age and at least one medicine.")
            return render(request, "patient_form.html", {"posted": request.POST})

        submission = PatientSubmission.objects.create(
            name=name, age=age, gender=gender, allergies=allergies,
            pregnant=pregnant, smokes=smokes, drinks=drinks, medicines_text=medicines_text
        )

        meds = submission.medicines_list()

        # 1) Call Groq to identify interactions from current meds + patient context
        groq_raw, groq_parsed = query_groq_interactions(
            name=name, age=age, gender=gender, allergies=allergies,
            pregnant=pregnant, smokes=smokes, drinks=drinks, medicines=meds
        )

        # 2) Run ML to get a probability score (demonstration)
        ml_prob = predict_interaction_probability(meds, pregnant, drinks, allergies)

        # Build ML summary text
        ml_summary = f"ML-based signal: probability of clinically relevant interaction = {ml_prob:.2f}."
        if ml_prob > 0.7:
            ml_summary += " (High likelihood — recommend clinical review.)"
        elif ml_prob > 0.4:
            ml_summary += " (Moderate likelihood — exercise caution.)"
        else:
            ml_summary += " (Low likelihood from local model.)"

        # Save report
        report = InteractionReport.objects.create(
            submission=submission,
            groq_response=groq_raw,
            ml_summary=ml_summary
        )

        return redirect(reverse("result", kwargs={"submission_id": submission.id}))

    # GET
    return render(request, "patient_form.html")

def result(request, submission_id):
    submission = get_object_or_404(PatientSubmission, id=submission_id)
    latest_report = submission.reports.order_by("-created_at").first()
    
    if latest_report and latest_report.groq_response:
        text = latest_report.groq_response
        if "---BEGIN-GROQ-OUTPUT---" in text:
            try:
                body = text.split("---BEGIN-GROQ-OUTPUT---",1)[1].split("---END-GROQ-OUTPUT---",1)[0]
            except Exception:
                body = text
        else:
            body = text
    else:
        body = "No Groq response available."

    return render(request, "result.html", {
        "submission": submission,
        "report": latest_report,
        "groq_body": body
    })

def add_new_med(request, submission_id):
    submission = get_object_or_404(PatientSubmission, id=submission_id)
    if request.method == "POST":
        new_med = request.POST.get("new_med", "").strip()
        if not new_med:
            messages.error(request, "Provide a medicine name.")
            return redirect(reverse("result", kwargs={"submission_id": submission.id}))
        
        # check interactions between new med and existing by calling Groq with updated list
        meds = submission.medicines_list()
        updated_meds = meds + [new_med.lower()]
        groq_raw, groq_parsed = query_groq_interactions(
            name=submission.name, age=submission.age, gender=submission.gender,
            allergies=submission.allergies, pregnant=submission.pregnant,
            smokes=submission.smokes, drinks=submission.drinks, medicines=updated_meds
        )
        ml_prob = predict_interaction_probability(updated_meds, submission.pregnant, submission.drinks, submission.allergies)
        ml_summary = f"After adding {new_med.title()}, ML prob = {ml_prob:.2f}."

        # Append to stored medicines_text
        submission.medicines_text = submission.medicines_text.strip() + "\n" + new_med
        submission.save()

        InteractionReport.objects.create(
            submission=submission,
            groq_response=groq_raw,
            ml_summary=ml_summary
        )

        messages.success(request, f"Added {new_med} and checked interactions.")
    return redirect(reverse("result", kwargs={"submission_id": submission.id}))

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

def chatbot(request):
    """Handle chatbot API requests"""
    if request.method == "POST":
        user_msg = request.POST.get("message", "")
        if not user_msg:
            return JsonResponse({"reply": "⚠️ Error: Empty message"})

        # Check if API key is configured
        if not hasattr(settings, 'GROQ_API_KEY') or not settings.GROQ_API_KEY:
            return JsonResponse({"reply": "⚠️ Error: Groq API key not configured. Please check your .env file."})

        headers = {"Authorization": f"Bearer {settings.GROQ_API_KEY}"}
        payload = {
            "model": "llama-3.3-70b-versatile",
            "messages": [
                {"role": "system", "content": "You are a medical assistant that checks drug interactions. Keep responses clear, short, and always recommend consulting a doctor."},
                {"role": "user", "content": user_msg}
            ],
            "temperature": 0.3
        }

        try:
            resp = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=30)
            data = resp.json()
            if resp.status_code != 200:
                # Extract error message if available
                msg = data.get("error", {}).get("message", "Unknown error")
                return JsonResponse({"reply": f"⚠️ Error: {msg}"})

            reply = data["choices"][0]["message"]["content"]
            return JsonResponse({"reply": reply})

        except Exception as e:
            return JsonResponse({"reply": f"⚠️ Request failed: {str(e)}"})

    return JsonResponse({"reply": "⚠️ Invalid request (use POST)"})

def chat_page(request):
    return render(request, "chatbot.html")

def detect_medicine_page(request):
    """Render upload page and show result if present."""
    return render(request, "detect.html", {})

def detect_medicine_api(request):
    """API endpoint: accept uploaded image and return detection result (JSON)."""
    if request.method != "POST":
        return JsonResponse({"error": "Use POST with multipart/form-data"}, status=405)

    image_file = request.FILES.get("image")
    if not image_file:
        return JsonResponse({"error": "No image uploaded"}, status=400)

    try:
        # Read image bytes
        image_bytes = image_file.read()
        # Convert to base64 string without newlines
        b64 = base64.b64encode(image_bytes).decode("utf-8").replace("\n", "")
        data_uri = f"data:{image_file.content_type};base64,{b64}"

        # Check if required settings are configured
        if not hasattr(settings, 'GROQ_MODEL2'):
            return JsonResponse({"error": "GROQ_MODEL2 not configured in settings"}, status=500)
        if not hasattr(settings, 'GROQ_API_KEY2') or not settings.GROQ_API_KEY2:
            return JsonResponse({"error": "GROQ_API_KEY2 not configured in settings"}, status=500)
        if not hasattr(settings, 'GROQ_API_URL2'):
            return JsonResponse({"error": "GROQ_API_URL2 not configured in settings"}, status=500)

        # Build Groq request payload (chat style with text + image_url parts)
        payload = {
            "model": settings.GROQ_MODEL2,
            "temperature": 0.0,
            "max_tokens": 1024,
            "top_p": 1,
            "stream": False,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text",
                         "text": "This is an image of a medicine. Identify the exact medicine name and give a small description of its primary usage in 2 sentence.do not bold text"},
                        {"type": "image_url",
                         "image_url": {"url": data_uri}}
                    ]
                }
            ]
        }

        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY2}",
            "Content-Type": "application/json"
        }

        resp = requests.post(settings.GROQ_API_URL2, headers=headers, json=payload, timeout=60)
        try:
            resp_json = resp.json()
        except Exception:
            return JsonResponse({"error": "Invalid JSON from Groq", "status_code": resp.status_code, "body": resp.text}, status=500)

        if resp.status_code != 200:
            # Extract message if possible
            err_msg = resp_json.get("error", {}).get("message") if isinstance(resp_json, dict) else None
            return JsonResponse({"error": err_msg or resp_json}, status=500)

        # Typical Groq response layout: choices -> [ { message: { content: ... } } ]
        try:
            choices = resp_json.get("choices", [])
            if not choices:
                return JsonResponse({"error": "No choices returned by model", "raw": resp_json}, status=500)

            message = choices[0].get("message", {})
            content = message.get("content")

            # content could be a string or structured; attempt to coerce to human text
            if isinstance(content, str):
                detected_text = content.strip()
            else:
                # If content is a list (text+image parts) or object, try to find text fields
                detected_text = None
                if isinstance(content, list):
                    parts = []
                    for p in content:
                        if isinstance(p, dict) and "text" in p:
                            parts.append(p["text"])
                    detected_text = "\n".join(parts).strip() if parts else str(content)
                else:
                    # fallback stringify
                    detected_text = str(content)

            return JsonResponse({"reply": detected_text})

        except Exception as e:
            return JsonResponse({"error": "Parsing response failed", "exception": str(e), "raw": resp_json}, status=500)

    except Exception as e:
        return JsonResponse({"error": "Server error", "exception": str(e)}, status=500)

# Add missing imports at the end if needed
from django.db.models import Count, Avg, Sum