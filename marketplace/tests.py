from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.test import RequestFactory, TestCase, override_settings
from django.urls import get_resolver, reverse

from config.views import custom_500

from .models import Conversation, Course, Listing, ListingAlert, Message, WishlistEntry


User = get_user_model()


class ListingWorkflowTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(
            email="seller@example.com",
            username="seller",
            password="Uncommon-book-password-384!",
            full_name="Textbook Seller",
        )
        self.other_student = User.objects.create_user(
            email="buyer@example.com",
            username="buyer",
            password="Uncommon-book-password-384!",
            full_name="Textbook Buyer",
        )
        self.admin = User.objects.create_superuser(
            email="admin@example.com",
            username="admin",
            password="Uncommon-admin-password-384!",
            full_name="Platform Admin",
        )
        self.course, _ = Course.objects.update_or_create(
            course_code="CSIT327",
            defaults={
                "course_name": "Information Management 2",
                "subject": "Information Systems",
            },
        )
        self.other_course = Course.objects.create(
            course_code="MATH210",
            course_name="Applied Mathematics",
            subject="Mathematics",
        )

    def create_listing(self, **overrides):
        values = {
            "seller": self.seller,
            "course": self.course,
            "title": "Database Systems",
            "edition": "4th",
            "condition": Listing.Condition.GOOD,
            "price": Decimal("250.00"),
        }
        values.update(overrides)
        return Listing.objects.create(**values)

    def listing_data(self, **overrides):
        values = {
            "course": self.course.pk,
            "title": "Database Systems",
            "edition": "4th",
            "condition": Listing.Condition.GOOD,
            "price": "250.00",
            "photo_url": "",
        }
        values.update(overrides)
        return values

    def test_student_can_create_and_browse_a_listing(self):
        self.client.force_login(self.seller)
        form_response = self.client.get(reverse("marketplace:listing_create"))
        self.assertContains(form_response, "Price (PHP)")
        response = self.client.post(
            reverse("marketplace:listing_create"),
            self.listing_data(),
        )

        listing = Listing.objects.get(title="Database Systems")
        self.assertRedirects(response, reverse("marketplace:listing_detail", args=[listing.pk]))
        self.assertEqual(listing.seller, self.seller)
        self.assertEqual(listing.status, Listing.Status.AVAILABLE)
        self.assertContains(self.client.get(reverse("marketplace:listing_catalog")), listing.title)
        self.assertContains(self.client.get(reverse("marketplace:my_listings")), listing.title)
        self.assertNotContains(
            self.client.get(reverse("marketplace:listing_detail", args=[listing.pk])),
            "Subject",
        )

    def test_seller_dashboard_summarizes_only_own_active_reserved_and_sold_listings(self):
        self.create_listing(title="Available book")
        self.create_listing(title="Reserved book", status=Listing.Status.RESERVED)
        self.create_listing(title="Sold book", status=Listing.Status.SOLD)
        self.create_listing(title="Removed book", status=Listing.Status.REMOVED)
        self.create_listing(title="Another seller's book", seller=self.other_student)
        self.client.force_login(self.seller)

        response = self.client.get(reverse("marketplace:seller_dashboard"))

        self.assertEqual(
            response.context["listing_counts"],
            {"available": 1, "reserved": 1, "sold": 1},
        )
        self.assertContains(response, "Available")
        self.assertContains(response, "Reserved")
        self.assertContains(response, "Sold")

    def test_seller_dashboard_requires_student_role_and_authentication(self):
        dashboard_url = reverse("marketplace:seller_dashboard")
        report_url = reverse("marketplace:activity_summary")
        self.assertRedirects(
            self.client.get(dashboard_url),
            f"{reverse('accounts:login')}?next={dashboard_url}",
        )
        self.assertRedirects(
            self.client.get(report_url),
            f"{reverse('accounts:login')}?next={report_url}",
        )

        self.client.force_login(self.admin)
        self.assertRedirects(
            self.client.get(dashboard_url),
            reverse("accounts:admin_dashboard"),
        )
        self.assertEqual(self.client.get(report_url).status_code, 200)

    def test_activity_report_groups_seller_listings_by_course_only(self):
        related_course = Course.objects.create(
            course_code="CSIT328",
            course_name="Business Analytics",
            subject="Information Systems",
        )
        self.create_listing(title="Course one listing")
        self.create_listing(
            title="Course two listing",
            course=related_course,
            status=Listing.Status.RESERVED,
        )
        self.create_listing(
            title="Other seller listing",
            seller=self.other_student,
            course=self.other_course,
            status=Listing.Status.SOLD,
        )
        self.client.force_login(self.seller)
        report_url = reverse("marketplace:activity_summary")

        course_response = self.client.get(report_url)
        self.assertEqual(len(course_response.context["summary_rows"]), 2)
        self.assertEqual(
            sum(row["listing_count"] for row in course_response.context["summary_rows"]),
            2,
        )
        first_course = course_response.context["summary_rows"][0]
        self.assertEqual(first_course["label"], "CSIT327 - Information Management 2")
        self.assertEqual(first_course["listing_count"], 1)
        self.assertNotContains(course_response, "Other seller listing")
        self.assertContains(course_response, "CSIT328 - Business Analytics")
        self.assertContains(course_response, "Course")
        self.assertNotContains(course_response, "Subject")
        self.assertNotContains(course_response, "Group report by")

        legacy_query_response = self.client.get(report_url, {"group_by": "subject"})
        self.assertEqual(
            legacy_query_response.context["summary_rows"],
            course_response.context["summary_rows"],
        )

    def test_admin_activity_report_includes_all_sellers_and_reports_by_course(self):
        self.create_listing(title="Seller one listing")
        self.create_listing(
            title="Seller two listing",
            seller=self.other_student,
            course=self.other_course,
            status=Listing.Status.SOLD,
        )
        self.create_listing(title="Removed listing", status=Listing.Status.REMOVED)
        self.client.force_login(self.admin)
        report_url = reverse("marketplace:activity_summary")

        response = self.client.get(report_url)
        self.assertTrue(response.context["is_admin"])
        self.assertEqual(sum(row["listing_count"] for row in response.context["summary_rows"]), 3)
        self.assertEqual(sum(row["removed_count"] for row in response.context["summary_rows"]), 1)
        self.assertContains(response, "CSIT327 - Information Management 2")
        self.assertNotContains(response, "Group report by")

    def test_placeholder_courses_are_available_as_listing_options(self):
        expected_courses = {
            "CSIT321": "Applications Development and Emerging Technologies",
            "CSIT340": "Industry Elective 1",
            "IT365": "Data Analytics 1",
            "CSIT212": "Quantitative Methods",
            "CSIT284": "Platform-based Development 3 (Mobile)",
            "CSIT227": "Object-oriented Programming1",
            "CSIT228": "Object-oriented Programming 2",
            "CSIT111": "Introduction to Computing",
        }
        actual_courses = dict(
            Course.objects.filter(course_code__in=expected_courses).values_list("course_code", "course_name")
        )
        self.assertEqual(actual_courses, expected_courses)

        self.client.force_login(self.seller)
        response = self.client.get(reverse("marketplace:listing_create"))
        for course_name in expected_courses.values():
            self.assertContains(response, course_name)

    def test_listing_form_rejects_nonpositive_price_and_missing_required_details(self):
        self.client.force_login(self.seller)

        price_response = self.client.post(
            reverse("marketplace:listing_create"),
            self.listing_data(price="0"),
        )
        self.assertEqual(price_response.status_code, 200)
        self.assertEqual(
            price_response.context["form"].errors["price"],
            ["Price must be greater than zero."],
        )

        for data in (
            self.listing_data(edition=""),
            self.listing_data(condition=""),
            self.listing_data(title="   "),
        ):
            response = self.client.post(reverse("marketplace:listing_create"), data)
            self.assertEqual(response.status_code, 200)

        self.assertEqual(Listing.objects.count(), 0)

    def test_seller_can_edit_delete_and_change_status_of_own_listing(self):
        listing = self.create_listing()
        self.client.force_login(self.seller)

        response = self.client.post(
            reverse("marketplace:listing_update", args=[listing.pk]),
            self.listing_data(title="Revised Database Systems", price="225.00"),
        )
        self.assertRedirects(response, reverse("marketplace:listing_detail", args=[listing.pk]))
        listing.refresh_from_db()
        self.assertEqual(listing.title, "Revised Database Systems")
        self.assertEqual(listing.price, Decimal("225.00"))

        response = self.client.post(
            reverse("marketplace:listing_update_status", args=[listing.pk]),
            {"status": Listing.Status.RESERVED},
        )
        self.assertRedirects(response, reverse("marketplace:listing_detail", args=[listing.pk]))
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.RESERVED)

        response = self.client.post(
            reverse("marketplace:listing_update_status", args=[listing.pk]),
            {"status": Listing.Status.SOLD},
        )
        self.assertRedirects(response, reverse("marketplace:listing_detail", args=[listing.pk]))
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.SOLD)

        self.client.post(
            reverse("marketplace:listing_update_status", args=[listing.pk]),
            {"status": Listing.Status.AVAILABLE},
            follow=True,
        )
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.SOLD)

        response = self.client.get(reverse("marketplace:listing_delete", args=[listing.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Listing.objects.filter(pk=listing.pk).exists())
        response = self.client.post(reverse("marketplace:listing_delete", args=[listing.pk]))
        self.assertRedirects(response, reverse("marketplace:my_listings"))
        self.assertFalse(Listing.objects.filter(pk=listing.pk).exists())

    def test_students_cannot_modify_another_sellers_listing(self):
        listing = self.create_listing()
        self.client.force_login(self.other_student)

        for route_name in ("listing_update", "listing_delete", "listing_update_status"):
            response = self.client.post(
                reverse(f"marketplace:{route_name}", args=[listing.pk]),
                self.listing_data(),
            )
            self.assertEqual(response.status_code, 404)

        self.assertContains(
            self.client.get(reverse("marketplace:listing_detail", args=[listing.pk])),
            listing.title,
        )

    def test_catalog_filters_by_course_edition_and_price(self):
        matching = self.create_listing()
        self.create_listing(
            title="Calculus",
            course=self.other_course,
            edition="2nd",
            price=Decimal("100.00"),
        )
        self.client.force_login(self.other_student)

        response = self.client.get(
            reverse("marketplace:listing_catalog"),
            {
                "course": self.course.pk,
                "edition": "4",
                "min_price": "200",
                "max_price": "300",
            },
        )

        self.assertContains(response, matching.title)
        self.assertNotContains(response, "Calculus")
        self.assertNotContains(response, "Subject")

    def test_course_code_format_and_twenty_active_listing_limit(self):
        with self.assertRaises(ValidationError):
            Course(course_code="csit327", course_name="Invalid code").full_clean()

        for index in range(20):
            self.create_listing(title=f"Book {index}")

        self.client.force_login(self.seller)
        response = self.client.post(
            reverse("marketplace:listing_create"),
            self.listing_data(title="Twenty-first book"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "at most 20")
        self.assertEqual(Listing.objects.count(), 20)

    def test_buyer_and_seller_can_exchange_listing_messages(self):
        listing = self.create_listing()
        buyer = self.other_student
        self.client.force_login(buyer)
        start_url = reverse("marketplace:message_thread", args=[listing.pk])

        self.assertContains(
            self.client.get(reverse("marketplace:listing_detail", args=[listing.pk])),
            "Message seller",
        )
        response = self.client.post(start_url, {"message_text": "Is this book still available?"})
        conversation = Conversation.objects.get(listing=listing, buyer=buyer)
        thread_url = reverse("marketplace:conversation_detail", args=[conversation.pk])
        self.assertRedirects(response, thread_url)
        first_message = Message.objects.get(conversation=conversation)
        self.assertEqual(first_message.sender, buyer)
        self.assertEqual(first_message.recipient, self.seller)
        self.assertFalse(first_message.is_read)

        response = self.client.post(thread_url, {"message_text": "   "})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Message text cannot contain only spaces.")
        self.assertEqual(Message.objects.filter(listing=listing).count(), 1)

        self.client.force_login(self.seller)
        inbox_response = self.client.get(reverse("marketplace:message_inbox"))
        self.assertContains(inbox_response, listing.title)
        self.assertContains(inbox_response, "@buyer")
        self.assertContains(inbox_response, "1 new")
        response = self.client.get(thread_url)
        self.assertContains(response, "Is this book still available?")
        self.assertContains(response, "Mark messages as read")
        first_message.refresh_from_db()
        self.assertFalse(first_message.is_read)

        response = self.client.post(thread_url, {"mark_read": "1"})
        self.assertRedirects(response, thread_url)
        first_message.refresh_from_db()
        self.assertTrue(first_message.is_read)

        response = self.client.post(thread_url, {"message_text": "Yes, it is available."})
        self.assertRedirects(response, thread_url)
        reply = Message.objects.get(sender=self.seller, listing=listing)
        self.assertEqual(reply.recipient, buyer)

        listing.status = Listing.Status.SOLD
        listing.save()
        self.client.force_login(buyer)
        response = self.client.get(thread_url)
        self.assertContains(response, "Yes, it is available.")
        reply.refresh_from_db()
        self.assertFalse(reply.is_read)

        response = self.client.post(thread_url, {"mark_read": "1"})
        self.assertRedirects(response, thread_url)
        reply.refresh_from_db()
        self.assertTrue(reply.is_read)

    def test_buyers_have_separate_private_threads_and_seller_sees_each_account(self):
        listing = self.create_listing()
        second_buyer = User.objects.create_user(
            email="second-buyer@example.com",
            username="second-buyer",
            password="Uncommon-book-password-384!",
            full_name="Second Buyer",
        )
        third_buyer = User.objects.create_user(
            email="third-buyer@example.com",
            username="third-buyer",
            password="Uncommon-book-password-384!",
            full_name="Third Buyer",
        )
        start_url = reverse("marketplace:message_thread", args=[listing.pk])

        self.client.force_login(self.other_student)
        self.client.post(start_url, {"message_text": "Buyer one is interested."})
        first_conversation = Conversation.objects.get(listing=listing, buyer=self.other_student)

        self.client.force_login(second_buyer)
        self.client.post(start_url, {"message_text": "Buyer two is interested."})
        second_conversation = Conversation.objects.get(listing=listing, buyer=second_buyer)
        self.assertNotEqual(first_conversation.pk, second_conversation.pk)

        first_thread = reverse("marketplace:conversation_detail", args=[first_conversation.pk])
        second_thread = reverse("marketplace:conversation_detail", args=[second_conversation.pk])
        self.assertEqual(self.client.get(first_thread).status_code, 404)

        self.client.force_login(self.other_student)
        first_response = self.client.get(first_thread)
        self.assertContains(first_response, "Buyer one is interested.")
        self.assertNotContains(first_response, "Buyer two is interested.")
        self.assertEqual(self.client.get(second_thread).status_code, 404)

        other_listing = self.create_listing(seller=second_buyer, title="Another textbook")
        self.client.force_login(third_buyer)
        self.client.post(
            reverse("marketplace:message_thread", args=[other_listing.pk]),
            {"message_text": "I am interested in another book."},
        )
        other_conversation = Conversation.objects.get(listing=other_listing, buyer=third_buyer)
        self.client.force_login(self.seller)
        self.assertEqual(
            self.client.get(
                reverse("marketplace:conversation_detail", args=[other_conversation.pk])
            ).status_code,
            404,
        )

        self.client.force_login(self.seller)
        inbox_response = self.client.get(reverse("marketplace:message_inbox"))
        self.assertContains(inbox_response, "buyer")
        self.assertContains(inbox_response, "second-buyer")
        self.assertEqual(inbox_response.content.decode().count(listing.title), 2)

        first_seller_thread = self.client.get(first_thread)
        self.assertContains(first_seller_thread, "Buyer one is interested.")
        self.assertNotContains(first_seller_thread, "Buyer two is interested.")
        second_seller_thread = self.client.get(second_thread)
        self.assertContains(second_seller_thread, "Buyer two is interested.")
        self.assertNotContains(second_seller_thread, "Buyer one is interested.")

        response = self.client.post(
            reverse("marketplace:listing_delete", args=[listing.pk]),
            follow=True,
        )
        self.assertContains(response, "cannot be deleted because it has messages")
        self.assertTrue(Listing.objects.filter(pk=listing.pk).exists())
        self.assertEqual(Message.objects.filter(listing=listing).count(), 2)

    def test_messaging_requires_student_role_and_authentication(self):
        listing = self.create_listing()
        inbox_url = reverse("marketplace:message_inbox")
        thread_url = reverse("marketplace:message_thread", args=[listing.pk])

        response = self.client.get(inbox_url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={inbox_url}")

        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(inbox_url), reverse("accounts:admin_dashboard"))
        self.assertRedirects(self.client.get(thread_url), reverse("accounts:admin_dashboard"))

        self.client.force_login(self.other_student)
        self.client.post(thread_url, {"message_text": "Can you tell me more about this book?"})
        conversation = Conversation.objects.get(listing=listing, buyer=self.other_student)
        conversation_url = reverse("marketplace:conversation_detail", args=[conversation.pk])
        self.client.force_login(self.admin)
        self.assertRedirects(
            self.client.get(conversation_url),
            reverse("accounts:admin_dashboard"),
        )

    def test_admin_can_remove_listing_but_students_cannot_open_moderation(self):
        listing = self.create_listing()
        self.client.force_login(self.other_student)
        self.client.post(reverse("marketplace:wishlist_add", args=[listing.pk]))
        self.assertEqual(self.client.get(reverse("marketplace:listing_moderation")).status_code, 403)
        self.assertEqual(self.client.get(reverse("marketplace:admin_panel")).status_code, 403)

        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/admin/"), "Admin panel")
        self.assertContains(self.client.get(reverse("marketplace:listing_moderation")), listing.title)
        response = self.client.post(reverse("marketplace:listing_remove", args=[listing.pk]))
        self.assertRedirects(response, reverse("marketplace:listing_moderation"))
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.REMOVED)
        alert = ListingAlert.objects.get(user=self.other_student, listing=listing)
        self.assertEqual(alert.status, Listing.Status.REMOVED)

    def test_custom_admin_can_manage_courses_and_cannot_delete_courses_with_listings(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("marketplace:course_create"),
            {
                "course_code": "csit399",
                "course_name": "Temporary Course",
                "subject": "Testing",
            },
        )
        self.assertRedirects(response, reverse("marketplace:course_list"))
        course = Course.objects.get(course_code="CSIT399")

        response = self.client.post(
            reverse("marketplace:course_update", args=[course.pk]),
            {
                "course_code": "CSIT399",
                "course_name": "Updated Temporary Course",
                "subject": "Testing",
            },
        )
        self.assertRedirects(response, reverse("marketplace:course_list"))
        course.refresh_from_db()
        self.assertEqual(course.course_name, "Updated Temporary Course")

        self.create_listing(course=course)
        response = self.client.post(reverse("marketplace:course_delete", args=[course.pk]), follow=True)
        self.assertContains(response, "cannot be deleted while textbook listings use it")
        self.assertTrue(Course.objects.filter(pk=course.pk).exists())

        empty_course = Course.objects.create(course_code="CSIT398", course_name="Unused Course")
        response = self.client.post(reverse("marketplace:course_delete", args=[empty_course.pk]))
        self.assertRedirects(response, reverse("marketplace:course_list"))
        self.assertFalse(Course.objects.filter(pk=empty_course.pk).exists())

    def test_anonymous_users_are_sent_to_login(self):
        response = self.client.get(reverse("marketplace:listing_catalog"))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('marketplace:listing_catalog')}",
        )

    @override_settings(DEBUG=False)
    def test_unknown_url_uses_custom_404_page(self):
        response = self.client.get("/not-a-real-marketplace-page/")

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "Page not found", status_code=404)

    @override_settings(DEBUG=False)
    def test_custom_500_page_does_not_expose_debug_details(self):
        self.assertIs(get_resolver().resolve_error_handler(500), custom_500)
        response = custom_500(RequestFactory().get("/"))

        self.assertEqual(response.status_code, 500)
        self.assertIn(b"Please try again later.", response.content)
        self.assertNotIn(b"Traceback", response.content)

    def test_student_can_add_view_and_remove_a_wishlist_entry(self):
        listing = self.create_listing()
        self.client.force_login(self.other_student)

        response = self.client.post(reverse("marketplace:wishlist_add", args=[listing.pk]))
        self.assertRedirects(response, reverse("marketplace:wishlist"))
        entry = WishlistEntry.objects.get(user=self.other_student, listing=listing)
        self.assertContains(self.client.get(reverse("marketplace:wishlist")), listing.title)

        response = self.client.post(reverse("marketplace:wishlist_add", args=[listing.pk]))
        self.assertRedirects(response, reverse("marketplace:wishlist"))
        self.assertEqual(WishlistEntry.objects.filter(user=self.other_student, listing=listing).count(), 1)

        self.client.force_login(self.seller)
        self.assertEqual(
            self.client.post(reverse("marketplace:wishlist_remove", args=[entry.pk])).status_code,
            404,
        )

        self.client.force_login(self.other_student)
        remove_url = reverse("marketplace:wishlist_remove", args=[entry.pk])
        response = self.client.get(remove_url)
        self.assertContains(response, "Remove “Database Systems” from your wishlist?")
        self.assertTrue(WishlistEntry.objects.filter(pk=entry.pk).exists())
        response = self.client.post(remove_url)
        self.assertRedirects(response, reverse("marketplace:wishlist"))
        self.assertFalse(WishlistEntry.objects.filter(pk=entry.pk).exists())

    def test_wishlist_removal_rolls_back_alert_if_entry_deletion_fails(self):
        listing = self.create_listing()
        entry = WishlistEntry.objects.create(user=self.other_student, listing=listing)
        alert = ListingAlert.objects.create(
            user=self.other_student,
            listing=listing,
            status=Listing.Status.RESERVED,
        )
        self.client.force_login(self.other_student)

        with patch.object(WishlistEntry, "delete", side_effect=DatabaseError("simulated failure")):
            with self.assertRaises(DatabaseError):
                self.client.post(reverse("marketplace:wishlist_remove", args=[entry.pk]))

        self.assertTrue(WishlistEntry.objects.filter(pk=entry.pk).exists())
        self.assertTrue(ListingAlert.objects.filter(pk=alert.pk).exists())

    def test_wishlist_status_changes_create_and_update_private_alerts(self):
        listing = self.create_listing()
        self.client.force_login(self.other_student)
        self.client.post(reverse("marketplace:wishlist_add", args=[listing.pk]))

        self.client.force_login(self.seller)
        self.client.post(
            reverse("marketplace:listing_update_status", args=[listing.pk]),
            {"status": Listing.Status.RESERVED},
        )
        alert = ListingAlert.objects.get(user=self.other_student, listing=listing)
        self.assertEqual(alert.status, Listing.Status.RESERVED)
        self.assertFalse(alert.is_read)

        self.client.force_login(self.other_student)
        self.assertContains(self.client.get(reverse("marketplace:listing_alerts")), "Reserved")
        self.assertContains(self.client.get(reverse("marketplace:listing_detail", args=[listing.pk])), listing.title)
        self.client.force_login(self.seller)
        self.assertEqual(
            self.client.post(reverse("marketplace:listing_alert_mark_read", args=[alert.pk])).status_code,
            404,
        )
        alert.refresh_from_db()
        self.assertFalse(alert.is_read)

        self.client.force_login(self.other_student)
        response = self.client.post(
            reverse("marketplace:listing_alert_mark_read", args=[alert.pk]),
            follow=True,
        )
        self.assertContains(response, "The listing alert has been marked as read.")
        alert.refresh_from_db()
        self.assertTrue(alert.is_read)

        self.client.force_login(self.seller)
        self.client.post(
            reverse("marketplace:listing_update_status", args=[listing.pk]),
            {"status": Listing.Status.SOLD},
        )
        alert.refresh_from_db()
        self.assertEqual(alert.status, Listing.Status.SOLD)
        self.assertFalse(alert.is_read)
        self.assertEqual(ListingAlert.objects.filter(user=self.other_student, listing=listing).count(), 1)

        self.client.force_login(self.seller)
        response = self.client.get(reverse("marketplace:listing_alerts"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, listing.title)

        self.client.force_login(self.other_student)
        entry = WishlistEntry.objects.get(user=self.other_student, listing=listing)
        self.client.post(reverse("marketplace:wishlist_remove", args=[entry.pk]))
        self.assertFalse(ListingAlert.objects.filter(user=self.other_student, listing=listing).exists())

    def test_only_available_other_students_listings_can_be_wishlisted(self):
        listing = self.create_listing()
        self.client.force_login(self.seller)
        response = self.client.post(reverse("marketplace:wishlist_add", args=[listing.pk]))
        self.assertRedirects(response, reverse("marketplace:listing_detail", args=[listing.pk]))
        self.assertFalse(WishlistEntry.objects.exists())

        listing.status = Listing.Status.SOLD
        listing.save()
        self.client.force_login(self.other_student)
        self.assertEqual(
            self.client.post(reverse("marketplace:wishlist_add", args=[listing.pk])).status_code,
            404,
        )
