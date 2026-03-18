import SupportForm from "@/components/SupportForm";

export default function Home() {
  return (
    <main className="min-h-screen flex flex-col items-center justify-center px-4 py-12">
      <div className="w-full max-w-2xl">
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-gray-900">FlowCRM Support</h1>
          <p className="mt-2 text-gray-600">
            How can we help? Fill out the form below and our team will get back
            to you.
          </p>
        </div>
        <SupportForm />
      </div>
    </main>
  );
}
